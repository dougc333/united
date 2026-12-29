"""Scores of a round on Colab with and without the answers whose rows and columns only one reader confirms (position.json), and for the pages that the first version and this one both answered, and for the English pages. Totals only.
    /Users/dc/geha/.venv/bin/python without.py rounds/round-2/results w0 w0b w1 w2       or the curve's folder with n0 n250 ..."""
import json, sys, zipfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / "colab"))
import corpus_count, rounds, task
folder, versions = Path(sys.argv[1]), sys.argv[2:]; weak = json.loads((HERE / "position.json").read_text())
with zipfile.ZipFile(HERE / "colab2/last.zip") as z: sets = {s: [json.loads(l) for l in z.read(f"work/{s}_exact.jsonl").decode().splitlines()] for s in ("dev", "test")}
for s, pages in sets.items():
    fam, base, read0 = {p["key"]: p["family"] for p in pages}, None, None; english = {p["key"] for p in pages if not corpus_count.spanish(p["answer"])}
    for v in versions:
        f = folder / f"{v}-{s}_exact.jsonl"; got = {r["key"]: r["text"] for r in map(json.loads, open(f))} if f.exists() else {}
        if len(got) < len(pages): continue
        w = {p["key"]: task.score(task.parse(got[p["key"]]), p["answer"])["wrong"] for p in pages}; firm = {k: x for k, x in w.items() if k not in set(weak[s])}; base = base or w
        read = {k for k in w if task.parse(got[k]) is not None}; read0 = read0 or read; both = {k: x for k, x in w.items() if k in read and k in read0}
        line = []
        for q in (w, firm, both, {k: x for k, x in w.items() if k in english}):
            lo, hi = rounds.spread(q, fam); b, c = sum(base[k] and not q[k] for k in q), sum(q[k] and not base[k] for k in q); line.append(f"{sum(q.values())} of {len(q)} = {sum(q.values()) / len(q):.1%} ({lo:.0%} to {hi:.0%}), {b} fixed {c} broken, chance {task.by_chance(b, c):.4f}")
        print(f"{s} {v:4} all: {line[0]} | confirmed: {line[1]} | {len(w) - len(read)} unreadable; read by {versions[0]} and {v}: {line[2]} | English: {line[3]}")
