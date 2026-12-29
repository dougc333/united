"""One pass of the whole agent over question sets. Every answer is saved as soon as it is there, so a stopped run goes on where it was.

bin/py search_evals/agent_run.py <name> <rules | claude-model-id> <set,set> <sources: distance,language,hospitals,hours,ages or none> "<expected>" [parallel] [from=<name>]
from=<name>: compared with that run. Exactly one thing may differ: one setting, or the code of the agent. Kept only if the score rises above the noise and no guardrail breaks.
Sets: practice, hard, everyday, more, sources. Answers: results/agent/<name>.jsonl. A plan line goes into the ledger before the first question, a result line after the last."""
import hashlib
import json
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from hillclimb import explain, kind
from provider_search import adapters, ledger
from provider_search.agent.claude_lm import ClaudeLM, PlanUsed
from provider_search.agent.rules import Rules
from provider_search.agent.session import Config, Session
from provider_search.data import HOME, index_path, read_only
from provider_search.pipelines.sources import PRINTED, SOURCES
from provider_search.evals.climb import Refused, changed, comparable, judge
from provider_search.evals.guardrails import broken, of_agent
from provider_search.evals import grade, grade_open  # noqa: F401  loaded now, so that a later edit can't change a running run

LEDGER = HOME / "results/ledger.jsonl"
LIMITS = HOME / "limits.json"


def questions(which: str) -> list[dict]:
    qs = json.loads((HOME / f"questions/{'questions' if which == 'practice' else which}.json").read_text())["questions"]
    if any(q["set"] == "held out" for q in qs):
        raise SystemExit("held-out questions are not for this script")
    return [q for q in qs if q["set"] != "test"]


def code_hash() -> str:
    files = sorted([*(HOME / "provider_search/agent").glob("*.py"), *(HOME / "provider_search/pipelines").glob("*.py"), HOME / "search_config.json", HOME / "plans.json"])
    return hashlib.sha256(b"\0".join(f.read_bytes() for f in files)).hexdigest()[:12]


def grader_hash() -> str:
    return hashlib.sha256(b"\0".join((HOME / "provider_search/evals" / f).read_bytes() for f in ("grade.py", "grade_open.py", "guardrails.py", "climb.py"))).hexdigest()[:12]


def read_rows(name: str) -> list[dict]:
    return [json.loads(x) for x in (HOME / "results/agent" / f"{name}.jsonl").read_text().splitlines()]


def compare(old: list[dict], new: list[dict], asked: list[dict], real_model: bool) -> dict:
    """The verdict, and every guardrail before and after."""
    by_id = {q["id"]: q for q in asked}
    a, b = of_agent(old, by_id, real_model), of_agent(new, by_id, real_model)
    right = lambda rows: {r["id"]: float(r["outcome"] == "right") for r in rows}  # noqa: E731
    return {**judge(right(old), right(new), {r["id"]: r["type"] for r in new}, broken(a, b, json.loads(LIMITS.read_text())["agent"])), "guardrails_before": a, "guardrails": b}


def main(name: str, model: str, sets: str, features: str, expected: str, parallel: str = "4", parent: str = "") -> None:
    asked = [q | {"from": s} for s in sets.split(",") for q in questions(s)]
    out = HOME / "results/agent" / f"{name}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    settings = {"model": model, "distance": "distance" in features, "language": "language" in features, **{k: True for k in PRINTED if k in features}, "search": "better", "compaction": "A", "sets": sets}
    now = {"data": index_path().stem, "questions_hash": hashlib.sha256(json.dumps(asked, sort_keys=True).encode()).hexdigest()[:12], "code": code_hash(), "grader": grader_hash(), "limits": hashlib.sha256(LIMITS.read_bytes()).hexdigest()[:12]}
    from loop import no_leaks
    no_leaks(asked)
    p, parent = None, parent.removeprefix("from=")
    if parent:
        p = next((e for e in ledger.read(LEDGER) if e["line"] == "result" and e.get("answers") == parent and e["decision"] != "failed"), None)
        if not p:
            raise Refused(f"no finished run {parent!r}")
        comparable(p, now)
        differ = changed(p["settings"], settings) + (["code of the agent"] if p["code"] != now["code"] else [])
        if len(differ) != 1:
            raise Refused(f"{len(differ)} things differ from {parent} ({', '.join(differ) or 'none'}), 1 may")
    changes = [{"setting": k, "old": p["settings"].get(k, p["code"]), "new": settings.get(k, now["code"])} for k in differ] if p else []
    old = next((e for e in ledger.read(LEDGER) if e["line"] == "plan" and e.get("answers") == name), None)
    if old and any(old.get(k) != v for k, v in {**now, "settings": settings}.items()):
        raise SystemExit("settings, code, data, grader or questions changed since this run began: use a new name")
    plan = old or ledger.add(LEDGER, {"line": "plan", "track": "agent", "kind": "try" if p else "baseline", "name": f"Agent: {model}" + "".join(f", {c['setting']}: {c['old']} to {c['new']}" for c in changes), "answers": name, "parent": p and p["run"], "changes": changes, "expected": expected, "settings": settings, **now})
    done = {json.loads(x)["id"] for x in out.read_text().splitlines()} if out.exists() else set()
    lm, lock, failed = Rules() if model == "rules" else ClaudeLM(model), threading.Lock(), []

    def one(q: dict) -> None:
        if q["id"] in done or getattr(lm, "stop", ""):
            return
        con, start = read_only(index_path()), time.time()
        s = Session(lm, con, Config(version="A", search="better", distance="distance" in features, language="language" in features, sources=tuple(k for k in PRINTED if k in features)))
        try:
            for earlier in q.get("before", []):
                s.send(earlier)
            r = s.send(q["text"])
        except PlanUsed:
            return
        except Exception as e:  # noqa: BLE001
            failed.append((q["id"], f"{type(e).__name__}: {e}"[:200]))
            return
        g = adapters.run_grade(q, r.answer or {}, s.log())
        row = {"id": q["id"], "from": q["from"], "type": kind(q), "before": q.get("before", []), "tricky": q.get("tricky"), "question": q["text"], "status": r.status, "answer": r.answer, "text": r.text, "tokens": r.tokens,
               "tool_calls": len(r.calls), "seconds": round(time.time() - start, 1), **g, **explain(q, r.answer, g["outcome"], s.log()), "log": s.transcript}
        con.close()
        with lock, open(out, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    with ThreadPoolExecutor(int(parallel)) as pool:
        list(pool.map(one, asked))
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    types = defaultdict(Counter)
    for r in rows:
        types[f"{r['from']}: {r['type']}"][r["outcome"]] += 1
    more = {"plan_used": [lm.first, lm.used, lm.week], "spent": lm.spent, "answered_by": sorted(lm.answered), "stopped": lm.stop} if model != "rules" else {}
    complete = len(rows) == len(asked)
    verdict = (compare(read_rows(parent), rows, asked, model != "rules") if p else {"guardrails": of_agent(rows, {q["id"]: q for q in asked}, model != "rules")}) if complete else {}
    ledger.add(LEDGER, {"run": plan["run"], "line": "result", "track": "agent", "kind": plan["kind"], "name": plan["name"], "answers": name, "parent": plan["parent"], "changes": plan["changes"], "settings": settings, **now, **verdict, "decision": "failed" if not complete else "baseline" if not p else "kept" if verdict["passes"] else "dropped",
                        "why": verdict.get("why", "") if complete else f"{len(rows)} of {len(asked)} answered; {lm.stop if more else ''} {failed[:3]}", "total": round(sum(r["outcome"] == "right" for r in rows) / len(asked), 4), "outcomes": dict(Counter(r["outcome"] for r in rows)), "types": types,
                        "repeats": 1, "tokens": sum(r["tokens"] for r in rows), "seconds": round(sum(r["seconds"] for r in rows)), **more, "questions": {r["id"]: r["outcome"] for r in rows}})
    print(len(rows), "of", len(asked), dict(Counter(r["outcome"] for r in rows)), more, failed[:5])
    print({k: v for k, v in verdict.items() if k in ("difference", "interval", "passes", "why", "guardrails_broken")})
    for k, c in types.items():
        print(f"{k:28}", dict(c))


def regrade(name: str, why: str, new: str) -> None:
    """Saved answers with the grader and the questions of today. No model runs; the old file and the old line stay."""
    old = next(e for e in ledger.read(LEDGER) if e["line"] == "result" and e.get("answers") == name)
    asked = [q | {"from": s} for s in old["settings"]["sets"].split(",") for q in questions(s)]
    by_id, rows = {q["id"]: q for q in asked}, read_rows(name)
    if (HOME / "results/agent" / f"{new}.jsonl").exists():
        raise Refused(f"{new} exists")
    if [q["text"] for q in asked if q["id"] in {r["id"] for r in rows}] != [r["question"] for r in sorted(rows, key=lambda r: list(by_id).index(r["id"]))]:
        raise Refused("the questions themselves changed")
    for r in rows:
        log = "\n".join(e["content"] for e in r["log"] if e["type"] in ("user", "tool"))
        g = adapters.run_grade(by_id[r["id"]], r["answer"] or {}, log)
        if g["outcome"] != r["outcome"]:
            print(r["id"], r["outcome"], "->", g["outcome"], g["why"][:80])
        r |= g | explain(by_id[r["id"]], r["answer"], g["outcome"], log)
    (HOME / "results/agent" / f"{new}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    head = {k: old[k] for k in ("settings", "code", "data")} | {"questions_hash": hashlib.sha256(json.dumps(asked, sort_keys=True).encode()).hexdigest()[:12], "grader": grader_hash(), "limits": hashlib.sha256(LIMITS.read_bytes()).hexdigest()[:12]}
    plan = ledger.add(LEDGER, {"line": "plan", "track": "agent", "kind": "regrade", "name": old["name"] + ", graded again", "answers": new, "parent": old["run"], "changes": [], "expected": why, **head})
    types = defaultdict(Counter)
    for r in rows:
        types[f"{r['from']}: {r['type']}"][r["outcome"]] += 1
    guard = of_agent(rows, by_id, old["settings"]["model"] != "rules")
    ledger.add(LEDGER, {"run": plan["run"], "line": "result", "track": "agent", "kind": "regrade", "name": plan["name"], "answers": new, "parent": old["run"], "changes": [], **head, "decision": "baseline", "why": why, "total": round(sum(r["outcome"] == "right" for r in rows) / len(asked), 4),
                        "outcomes": dict(Counter(r["outcome"] for r in rows)), "types": types, "guardrails": guard, "repeats": 1, "questions": {r["id"]: r["outcome"] for r in rows}})
    print(dict(Counter(r["outcome"] for r in rows)), {k: dict(v) for k, v in types.items()}, guard)


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "regrade":
        sys.exit(regrade(*sys.argv[2:]))
    if len(sys.argv) < 6:
        sys.exit(__doc__)
    try:
        main(*sys.argv[1:8])
    except Refused as e:
        sys.exit(f"Refused: {e}")
