"""Before against after: tables, real hard pages, and the go or stop rule.   python result.py WORK OUT"""
import json, sys
from pathlib import Path
import task
work, out = Path(sys.argv[1]), Path(sys.argv[2])
pages = {p["key"]: p for p in map(json.loads, open(work / "dev_exact.jsonl"))}
def table(f):
    got = {r["key"]: task.parse(r["text"]) for r in map(json.loads, open(f))} if f else {k: p["draft"] for k, p in pages.items()}
    return {k: task.score(got.get(k), p["answer"]) for k, p in pages.items()}
runs = {"code draft": table(None), "before training": table(out / "before.jsonl"), "after training": table(out / "after.jsonl")}
hard = {n: json.loads((out / f"hard-{f}.json").read_text()) for n, f in zip(runs, ("draft", "before", "after"))}
print(f"{'':17}{'pages with a wrong table':>26}{'unreadable':>12}{'cells right':>13}{'real hard pages that pass':>27}")
for n, r in runs.items():
    print(f"{n:17}{sum(x['wrong'] for x in r.values()):>19} of {len(r):<3}{sum(x['unread'] for x in r.values()):>12}{sum(x['cells_right'] for x in r.values()) / sum(x['cells'] for x in r.values()):>13.1%}{sum(not x['fail'] for x in hard[n].values()):>20} of {len(hard[n]):<3}")
b, a = ("before training", "after training"); ok = lambda n: sum(not x["fail"] for x in hard[n].values()); lost = lambda n: sum(x["lost"] for x in hard[n].values())
rules = task.gate({k: x["wrong"] for k, x in runs[b].items()}, {k: x["wrong"] for k, x in runs[a].items()}, ok(b), ok(a), lost(b), lost(a))
print(); [print("yes " if y else "NO  ", t) for t, y in rules]
go = all(y for _, y in rules); print("\nRESULT:", "GO ON to round 1" if go else "STOP, as agreed")
(out / "result.json").write_text(json.dumps({"go": go, "rules": rules, "tables": runs, "hard": hard}, ensure_ascii=False, indent=1))
