"""The compaction test with stand-in models. Free.  bin/py search_evals/compaction_eval.py [sessions] [budget in tokens]

Shows what the code around a model keeps, not how well a real model summarizes. Every row goes to runs/compaction-stand-in-<budget>.json."""
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from provider_search.data import RUNS, index_path, read_only
from provider_search.evals.compaction_run import VERSIONS, play, rates, stops
from provider_search.evals.plant_facts import make_session
from provider_search.evals.stand_ins import HABITS, SUMMARIZERS

BUDGET = int(sys.argv[2]) if len(sys.argv) > 2 else 12_000
SESSIONS = int(sys.argv[1]) if len(sys.argv) > 1 else 5


def one(seed: int) -> list[dict]:
    con = read_only(index_path())
    made = make_session(con, seed)
    at = stops(con, made, BUDGET)
    first = play(con, made, BUDGET, "A", next(iter(SUMMARIZERS)), at=at)             # A never calls a summarizer, so one run serves all three
    return [{**r, "summarizer": s} for s in SUMMARIZERS for r in first] + [r for v in "BCDEF" for s in SUMMARIZERS for r in play(con, made, BUDGET, v, s, at=at)]


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        rows = [r for rs in pool.map(one, range(1, SESSIONS + 1)) for r in rs]
    (RUNS / f"compaction-stand-in-{BUDGET}.json").write_text(json.dumps({"data": index_path().stem, "budget": BUDGET, "rows": rows}))
    LAST = max(r["stop"] for r in rows)
    pick = lambda **w: [r for r in rows if all(r[k] == x for k, x in w.items())]  # noqa: E731
    print(f"{SESSIONS} sessions, 20 facts each, context limit {BUDGET} tokens, {index_path().stem}\n")
    for s in SUMMARIZERS:
        print(f"Facts left in the context: kept/changed/lost, when the summarizer {s}")
        for v, name in VERSIONS.items():
            cells = []
            for stop in range(1, LAST + 1):
                rs = pick(version=v, summarizer=s, stop=stop, habit=HABITS[0])
                c = Counter(r["state"] for r in rs)
                cells.append(f"{c['kept']:3}/{c['changed']}/{c['lost']:<3} ({sum(r['compactions'] for r in rs) / len(rs):.1f}x{' e' + format(sum(r['emptied'] for r in rs) / len(rs), '.0f') if v == 'B' else ''})")
            print(f"  {v} {name:32}", "  ".join(cells))
    print("\nKept at the last stop, by kind of fact (summarizer keeps every fact it sees)")
    kinds = list(dict.fromkeys(r["kind"] for r in rows))
    print(" " * 6 + " | ".join(kinds))
    for v in VERSIONS:
        print(f"  {v}  ", " | ".join(f"{sum(r['state'] == 'kept' for r in rs)}/{len(rs)}" for k in kinds for rs in [pick(version=v, summarizer="keeps every fact it sees", stop=LAST, habit=HABITS[0], kind=k)]))
    print("\nAnswers at the last stop: right / hallucination over all / over facts not kept, and steps for one answer")
    for s in SUMMARIZERS:
        print(f" summarizer {s}")
        for v in VERSIONS:
            cells = []
            for h in HABITS:
                rs = pick(version=v, summarizer=s, stop=LAST, habit=h)
                x = rates(rs)
                lost = x["hallucination when lost"]
                cells.append(f"{h}: {x['right']:.0%} / {x['hallucination']:.0%} / {'-' if lost is None else format(lost, '.0%')} ({sum(r['steps'] for r in rs) / len(rs):.1f})")
            print(f"  {v} ", "   ".join(cells))
    from provider_search.data import HOME
    out = [{"version": v, "name": VERSIONS[v], "summarizer": s, "stop": stop, "facts": len(rs), **{k: sum(r["state"] == k for r in rs) for k in ("kept", "changed", "lost")},
            "compactions": sum(r["compactions"] for r in rs) / len(rs), "emptied": sum(r["emptied"] for r in rs) / len(rs),
            "kept_by_kind": {k: [sum(r["state"] == "kept" for r in rs if r["kind"] == k), sum(r["kind"] == k for r in rs)] for k in kinds},
            "answers": {h: rates(pick(version=v, summarizer=s, stop=stop, habit=h)) for h in HABITS}}
           for v in VERSIONS for s in SUMMARIZERS for stop in range(1, LAST + 1) for rs in [pick(version=v, summarizer=s, stop=stop, habit=HABITS[0])]]
    (HOME / "results").mkdir(exist_ok=True)
    (HOME / f"results/compaction-{BUDGET}.json").write_text(json.dumps({"models": "stand-ins, no real model", "sessions": SESSIONS, "facts_per_session": 20, "budget": BUDGET, "data": index_path().stem, "results": out}, indent=1))
