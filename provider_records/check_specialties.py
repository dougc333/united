"""Lists specialties that look cut or broken: the tail or head of a longer one, a word broken by a space, or very rare. Reads one run in providers/out.

    bin/py provider_records/check_specialties.py v3-all"""
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

run = sys.argv[1]
db = sqlite3.connect(f"file:{Path(__file__).resolve().parent.parent / 'providers' / 'out' / run / 'providers.db'}?mode=ro", uri=True)
S = {s: (n, d, w) for s, n, d, w in db.execute("select specialty, count(*), count(distinct path), min(path||'#'||page) from rows where specialty<>'' and layout<>'table' group by 1")}
squeezed = defaultdict(list)
for s in S:
    squeezed[re.sub(r"[^a-záéíóúñü]", "", s.lower())].append(s)
broken = {s: max(v, key=lambda x: S[x][0]) for v in squeezed.values() for s in v if len(v) > 1 and s != max(v, key=lambda x: S[x][0])}
two = [s for s in S if " / " in s]
tails = {s: next(x for x in two if x != s and (x.endswith(" " + s) and " / " not in s and s not in {y.strip() for z in two for y in z.split(" / ")[:1]})) for s in S
         if any(x != s and x.endswith(" " + s) and " / " not in s for x in two) and s not in {y.strip() for z in two for y in z.split(" / ")[:1]}}
heads = {s: next(x for x in two if x.startswith(s) and x != s) for s in S if (s.endswith((" /", "/", " De", " Y", " And", " &")) or " / " in s) and any(x.startswith(s) and x != s for x in two)}
rare = [s for s, (n, d, _) in S.items() if n < 5 and s not in broken and s not in tails and s not in heads]
print(f"{len(S)} specialties in {run}")
for name, found in (("the end of a longer one", tails), ("the start of a longer one", heads), ("same letters, other spaces or marks", broken), ("under 5 entries", {s: "" for s in rare})):
    print(f"\n{name}: {len(found)} names, {sum(S[s][0] for s in found)} entries")
    for s in sorted(found, key=lambda s: -S[s][0])[:25]:
        print(f"  {S[s][0]:7} {s!r}  <  {found[s]!r}  {S[s][2].split('/')[-1]}")
