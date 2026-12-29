"""The record of the hill climbing. Search changes are now tried by temporal_check.py on questions/large.json, one at a time, and kept only if they also gain in states that are never tuned on.

bin/py search_evals/loop.py show                                          the settings in use, and all runs with their number of questions and range
bin/py search_evals/loop.py measure <run> <setting>=<value> "<expected>"  one change on the small set of 320, never kept: to learn what a part does there
bin/py search_evals/loop.py correct <run> "<what was wrong>"              a new line, the old one stays
bin/py search_evals/loop.py check                                         is the ledger unbroken
bin/py search_evals/loop.py versions                                      writes results/versions.json for the front end

try, pair, simpler and baseline worked on the 320 questions. They are closed: most of what they kept fell apart on 7,800 other questions."""
import hashlib
import json
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from provider_search import ledger
from provider_search.data import HOME, index_path
from provider_search.evals.guardrails import broken, leaks
from provider_search.evals.climb import Refused, changed, comparable, judge
from provider_search.pipelines.search import CONFIG, Settings

LEDGER = HOME / "results/ledger.jsonl"
LIMITS = HOME / "limits.json"
CLOSED = ("try", "pair", "simpler", "baseline")       # they worked on 320 questions, see above
PRINTS = HOME / "held_out/fingerprints.json"
GRADER = ["evals/climb.py", "evals/guardrails.py", "evals/report.py"]
CODE = ["pipelines/search.py", "pipelines/everyday.py", "data.py", "evals/report.py", "adapters.py"]


def sha(*texts: bytes) -> str:
    return hashlib.sha256(b"\0".join(texts)).hexdigest()[:12]


def state() -> dict:
    from hillclimb import FILE, PRACTICE
    if FILE["data"] != index_path().stem:
        raise Refused("the answers belong to older data. Run: evaluate.py refresh")
    return {"data": index_path().stem, "questions_hash": sha(json.dumps(PRACTICE, sort_keys=True).encode()), "grader": sha(*[(HOME / "provider_search" / f).read_bytes() for f in GRADER]), "limits": sha(LIMITS.read_bytes()), "code": sha(*[(HOME / "provider_search" / f).read_bytes() for f in CODE], (HOME / "hillclimb.py").read_bytes())}


def score(settings: dict) -> tuple[dict[str, float], dict[str, str]]:
    from hillclimb import PRACTICE, one_search
    with ProcessPoolExecutor(4) as pool:
        rows = [r for r in pool.map(one_search, [(settings, q) for q in PRACTICE], chunksize=8) if r]
    return {i: round(v, 3) for i, _, v in rows}, {i: k for i, k, _ in rows}


def by_type(scores: dict[str, float], kinds: dict[str, str]) -> dict:
    by = defaultdict(list)
    for i, v in scores.items():
        by[kinds[i]].append(v)
    return {k: {"n": len(v), "first_10": round(sum(v) / len(v), 3)} for k, v in by.items()}


def no_leaks(questions: list[dict]) -> None:
    """The tuned code may not hold questions or answers. Held-out questions are compared by fingerprint; the loop never opens them."""
    files = [*(HOME / "provider_search/agent").glob("*.py"), *(HOME / "provider_search/pipelines").glob("*.py"), CONFIG]
    if found := leaks(files, questions, frozenset(json.loads(PRINTS.read_text()) if PRINTS.exists() else ())):
        raise Refused("the code holds questions or answers: " + "; ".join(found[:5]))


def results() -> dict[int, dict]:
    return {e["run"]: e for e in ledger.read(LEDGER) if e["line"] == "result" and e.get("questions") and e.get("track") != "agent"}


def value_of(text: str) -> tuple[str, object]:
    name, _, value = text.partition("=")
    if name not in Settings().dict():
        raise Refused(f"no setting {name!r}. There are: {', '.join(Settings().dict())}")
    return name, json.loads(value)


def run(kind: str, parent: dict | None, settings: dict, expected: str, name: str = "") -> dict:
    """Plan line, measurement, result line. kind: baseline, try, pair, measure."""
    settings, now = Settings.of(settings).dict(), state()
    if len(expected.split()) < 2:
        raise Refused("write down the expected gain before the run")
    from hillclimb import PRACTICE
    no_leaks(PRACTICE)
    names = changed(parent["settings"], settings) if parent else []
    if parent:
        comparable(parent, now)
        if kind == "simpler" and any(settings[n] not in (getattr(Settings(), n), list(Settings.weights)) for n in names):
            raise Refused("simpler only sets parts back to plain BM25")
        if len(names) != {"pair": 2, "simpler": max(1, len(names))}.get(kind, 1):
            raise Refused(f"{len(names)} settings differ from run {parent['run']} ({', '.join(names) or 'none'}), {'2' if kind == 'pair' else '1'} may")
        if kind in ("pair", "simpler"):
            alone = [r for r in results().values() if r.get("parent") == parent["run"] and r["kind"] in ("try", "measure")]
            for n in names:
                if not any(changed(parent["settings"], r["settings"]) == [n] and r["settings"][n] == settings[n] for r in alone):
                    raise Refused(f"try {n}={json.dumps(settings[n])} alone first, from run {parent['run']}")
    plan = ledger.add(LEDGER, {"line": "plan", "kind": kind, "name": name or (", ".join(f"{n}: {json.dumps(parent['settings'][n])} to {json.dumps(settings[n])}" for n in names) or "Baseline"), "parent": parent and parent["run"],
                               "changes": [{"setting": n, "old": parent["settings"][n], "new": settings[n]} for n in names], "expected": expected, "settings": settings, **now})
    out = {"run": plan["run"], "line": "result", "kind": kind, "name": plan["name"], "parent": plan["parent"], "changes": plan["changes"], "settings": settings, **now}
    try:
        if parent and parent["code"] != now["code"] and score(parent["settings"])[0] != parent["questions"]:
            raise Refused(f"the code gives other scores for run {parent['run']} than before. Record a new baseline first.")
        begin = time.time()
        scores, kinds = score(settings)
        guard = {"types": {k: v["first_10"] for k, v in by_type(scores, kinds).items()}, "seconds": round(time.time() - begin, 1)}
        if state() != now:
            raise Refused("code, data or questions changed during the run")
        verdict = judge(parent["questions"], scores, kinds, broken(parent["guardrails"], guard, json.loads(LIMITS.read_text())["search"])) if parent else {}
        if kind == "simpler":                # not better, but not worse than the limit, and less to explain
            least = json.loads(LIMITS.read_text())["simpler, total"]
            fine = verdict["interval"][0] >= -least
            verdict |= {"passes": fine and not verdict["worse_types"] and not verdict["guardrails_broken"], "why": verdict["why"] + f"; simpler, and it may {'only lose less than' if fine else 'lose more than'} {least:.0%}"}
        decision = "baseline" if not parent else "measured" if kind == "measure" else "kept" if verdict["passes"] else "dropped"
        out |= {"total": round(sum(scores.values()) / len(scores), 4), "scores": by_type(scores, kinds), "guardrails": guard, **verdict, "decision": decision, "repeats": 1, "questions": scores}
    except BaseException as e:
        ledger.add(LEDGER, out | {"decision": "failed", "why": f"{type(e).__name__}: {e}"})
        raise
    entry = ledger.add(LEDGER, out)
    if decision in ("kept", "baseline") and name != "Plain BM25":
        use(entry)
    write_versions()
    return entry


def use(entry: dict) -> None:
    CONFIG.write_text(json.dumps({"run": entry["run"], "settings": entry["settings"]}, indent=1) + "\n")


def in_use() -> dict:
    now = json.loads(CONFIG.read_text())
    entry = results().get(now["run"])
    if not entry or Settings.of(now["settings"]).dict() != entry["settings"]:
        raise Refused("search_config.json was changed by hand, or has no run yet. Record a baseline: loop.py baseline current \"<why>\"")
    return entry


def write_versions() -> None:
    """results/versions.json for the front end, made from the ledger."""
    lines = ledger.read(LEDGER)
    plans, versions = {e["run"]: e for e in lines if e["line"] == "plan"}, []
    for e in lines:
        if e["line"] == "imported":
            versions.append(e["record"] | {"id": e["run"], "imported": True})
        elif e["line"] == "try":
            versions.append({"id": f"{e['run']}.{e['round']} {e['name']}", "date": e["at"][:10], "name": e["name"], "change": ", ".join(f"{k}: {json.dumps(v)}" for k, v in e["change"].items()), "decision": e["decision"], "why": e["why"], "parent": e["run"],
                             "large": {"n": plans[e["run"]].get("n"), "gains": e["gains"]}})
        elif e["line"] == "result" and e.get("track") == "large check":
            if e["kind"] == "climb":
                versions.append({"id": e["run"], "date": e["at"][:10], "name": e["name"], "decision": "kept", "settings": e["settings"], "large": {"scores": e["scores"]}})
        elif e["line"] == "result" and e.get("track") != "agent":
            versions.append({"id": e["run"], "date": e["at"][:10], "name": e["name"], "change": "; ".join(f"{c['setting']} from {json.dumps(c['old'])} to {json.dumps(c['new'])}, compared with run {e['parent']}" for c in e["changes"]) or "Nothing: a starting point to compare with.",
                             "expected_gain": plans[e["run"]]["expected"], "scores": e.get("scores"), "broke": e.get("lost", []), "gained": e.get("gained", []), "decision": e["decision"], "why": e.get("why", ""), "data": e["data"], "questions": e.get("questions", {}),
                             "parent": e["parent"], "difference": e.get("difference"), "interval": e.get("interval")})
        elif e["line"] == "correction":
            next(v for v in versions if v["id"] == e["of"]).setdefault("corrections", []).append(e["text"])
    head = json.loads((HOME / "results/sets.json").read_text())
    (HOME / "results/versions.json").write_text(json.dumps({**head, "versions": versions}, indent=1, ensure_ascii=False))


def line(e: dict) -> str:
    if e["line"] == "imported":
        return f"{e['run']:>3}  imported  {e['record']['name']}"
    d = f"{100 * e['difference']:+6.1f} [{100 * e['interval'][0]:+.1f}, {100 * e['interval'][1]:+.1f}]" if e.get("interval") else ""
    return f"{e['run']:>3}  {e['decision']:9} {e['name']:55} {100 * e['total'] if 'total' in e else 0:5.1f}%  from {e['parent']}  {d}  gained {len(e.get('gained', []))} lost {len(e.get('lost', []))}  {e.get('why', '')}"


def large_line(e: dict) -> str:
    """A try, or the scores of a finished check, each with its number of questions and range."""
    f = lambda m: f"{100 * m[0]:+.1f} [{100 * m[1]:+.1f}, {100 * m[2]:+.1f}]"  # noqa: E731
    if e["line"] == "try":
        return f"{e['run']:>3}  {e['decision']:9} {e['name']:40} " + "  ".join(f"{form} {s} {f(m)}" for form, g in e["gains"].items() for s, m in g.items()) + f"  {e['why'][:80]}"
    if e["kind"] == "climb":
        return f"{e['run']:>3}  {'kept':9} {json.dumps({k: v for k, v in e['settings'].items() if v and k not in ('weights', 'index_text')})} " + "  ".join(f"{form} {s} {f(x['score']).replace('+', '')} n={x['n']}" for form, g in e["scores"]["kept"].items() for s, x in g.items())
    return f"{e['run']:>3}  measured  {e['name']}: keep {', '.join(e['keep'])}; drop {', '.join(e['drop'])}"


def main(args: list[str]) -> None:
    what, rest = (args or ["help"])[0], args[1:]
    if what in CLOSED:
        raise Refused("320 questions are too few to keep a change. Use: temporal_check.py climb <plan.json>")
    if what == "try" and len(rest) == 2:
        p = in_use()
        print(line(run("try", p, p["settings"] | dict([value_of(rest[0])]), rest[1])))
    elif what == "pair" and len(rest) == 3:
        p = in_use()
        print(line(run("pair", p, p["settings"] | dict(map(value_of, rest[:2])), rest[2])))
    elif what == "simpler" and len(rest) >= 2:
        p = in_use()
        print(line(run("simpler", p, p["settings"] | dict(map(value_of, rest[:-1])), rest[-1])))
    elif what == "measure" and len(rest) == 3:
        p = results()[int(rest[0])]
        print(line(run("measure", p, p["settings"] | dict([value_of(rest[1])]), rest[2])))
    elif what == "baseline" and len(rest) == 2 and rest[0] in ("current", "plain"):
        print(line(run("baseline", None, Settings().dict() if rest[0] == "plain" else json.loads(CONFIG.read_text())["settings"], rest[1], "Plain BM25" if rest[0] == "plain" else "Baseline: the settings in use")))
    elif what == "correct" and len(rest) == 2:
        if int(rest[0]) not in {e["run"] for e in ledger.read(LEDGER)}:
            raise Refused(f"no run {rest[0]}")
        ledger.add(LEDGER, {"run": int(rest[0]), "line": "correction", "of": int(rest[0]), "text": rest[1]})
        write_versions()
    elif what == "show":
        print(CONFIG.read_text())
        print("\n".join(line(e) for e in ledger.read(LEDGER) if e["line"] == "imported" or (e["line"] == "result" and e.get("track") != "large check")))
        print("\n".join(large_line(e) for e in ledger.read(LEDGER) if e.get("track") == "large check" and e["line"] in ("try", "result")))
    elif what == "versions":
        write_versions()
    elif what == "check":
        print(len(ledger.read(LEDGER)), "lines, unbroken")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (Refused, ledger.Broken) as e:
        sys.exit(f"Refused: {e}")
