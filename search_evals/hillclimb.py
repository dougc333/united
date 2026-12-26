"""The records for the hill climbing view, and the free results as files for the front end (results/, see FRONT_END.md).

bin/py search_evals/hillclimb.py search <plain|better|everyday>   measures one search version and prints its scores and what broke since the last kept one
bin/py search_evals/hillclimb.py answers [practice|hard|everyday] the whole agent with fixed rules instead of a model, on one set
Practice questions only. A record in versions.json is written by hand from the first command: a reason and an expected gain can't be measured."""
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from provider_search import adapters
from provider_search.data import HOME, index_path, read_only
from provider_search.evals.report import providers_of

RESULTS = HOME / "results"
FILE = json.loads((HOME / "questions/questions.json").read_text())
PRACTICE = [q for q in FILE["questions"] if q["set"] == "practice"]


def kind(q: dict) -> str:
    return "everyday word" if q["type"] == "misspelled" and q["mode"] == "any" else q["type"]


def one_search(job: tuple[str, dict]) -> tuple[str, str, float] | None:
    """The share of the right providers in the first 10 results, as in report.py."""
    version, q = job
    if q["mode"] == "none" and q["ask"] != "name":
        return None
    con, key = read_only(index_path()), set(q["key"]["providers"])
    got = set(providers_of(con, adapters.run_search(con, q["text"], 10, version)))
    con.close()
    return q["id"], kind(q), float(not got) if q["mode"] == "none" else float(bool(got & key)) if q["mode"] in ("value", "any") else len(got & key) / len(key)


def explain(q: dict, answer: dict | None, outcome: str, log: str) -> dict:
    """Short texts for a list of mistakes. layer: 'search' if a provider of the key was never shown to the agent, else 'agent'. Mistakes in the data can't be told by code."""
    if q["mode"] == "open":
        a = answer or {}
        return {"expected": q["good"]["text"], "got": a.get("text", "no answer"), "layer": None if outcome == "right" else "data" if q.get("data_open") else "agent"}
    key, a = list(q["key"]["providers"].values()), answer or {}
    short = lambda xs: "; ".join(xs[:3]) + (f" and {len(xs) - 3} more" if len(xs) > 3 else "")  # noqa: E731
    expected = "not in the directories" if q["mode"] == "none" else str(q["key"]["count"]) if q["mode"] == "count" else short([" ".join([p["names"][0], *(p["phones"][:1] if q["ask"] == "phone" else [f"NPI {p['npi']}"])]) for p in key])
    got = str(a["count"]) if "count" in a else short([" ".join(str(v) for v in p.values()) for p in a.get("providers", [])]) or a.get("text", "no answer")
    seen = [p["npi"] in log for p in key]
    enough = any(seen) if q["mode"] in ("value", "any") else all(seen)
    return {"expected": expected, "got": got, "layer": None if outcome == "right" else "agent" if enough or q["mode"] in ("none", "count") else "search"}


def one_answer(q: dict) -> dict:
    from provider_search.agent.rules import Rules
    from provider_search.agent.session import Config, Session
    s = Session(Rules(), read_only(index_path()), Config(version="A", search="everyday"))
    for earlier in q.get("before", []):
        s.send(earlier)
    r = s.send(q["text"])
    s.con.close()
    g = adapters.run_grade(q, r.answer or {}, s.log())
    return {"id": q["id"], "type": kind(q), "before": q.get("before", []), "tricky": q.get("tricky"), "question": q["text"], "status": r.status, "answer": r.answer, "tokens": r.tokens, "tool_calls": len(r.calls) - 1,
            **g, **explain(q, r.answer, g["outcome"], s.log()), "log": s.transcript}


if __name__ == "__main__":
    if FILE["data"] != index_path().stem or len(sys.argv) < 2:
        sys.exit(__doc__ if len(sys.argv) < 2 else "The answers belong to older data. Run: evaluate.py refresh")
    RESULTS.mkdir(exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        if sys.argv[1] == "search":
            values = [v for v in pool.map(one_search, [(sys.argv[2], q) for q in PRACTICE], chunksize=8) if v]
            by = defaultdict(list)
            for _, k, v in values:
                by[k].append(v)
            questions = {i: round(v, 3) for i, _, v in values}
            versions = json.loads((RESULTS / "versions.json").read_text())["versions"] if (RESULTS / "versions.json").exists() else []
            last = next((v for v in reversed(versions) if v["decision"] == "kept" and v.get("questions")), None)
            print(json.dumps({"scores": {k: {"n": len(v), "first_10": round(sum(v) / len(v), 3)} for k, v in by.items()}, "data": FILE["data"],
                              "broke": sorted(i for i, v in questions.items() if last and v < last["questions"].get(i, 0)), "questions": questions}))
        else:
            which = sys.argv[2] if len(sys.argv) > 2 else "practice"
            asked = PRACTICE if which == "practice" else json.loads((HOME / f"questions/{which}.json").read_text())["questions"]
            rows = list(pool.map(one_answer, asked, chunksize=4))
            types = defaultdict(Counter)
            for r in rows:
                types[r["type"]][r["outcome"]] += 1
            (RESULTS / ("answers.json" if which == "practice" else f"answers-{which}.json")).write_text(json.dumps({"agent": "fixed rules instead of a model", "set": which, "data": FILE["data"], "by_type": types, "rows": rows}, ensure_ascii=False))
            for k, c in types.items():
                print(f"{k:15}", dict(c))
            print("total", dict(Counter(r["outcome"] for r in rows)))
