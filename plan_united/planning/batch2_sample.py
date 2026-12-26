"""A varied sample of batch 2: pages with tables from every kind of document, and some without. Writes batch2_sample.txt (rel_path, page, kind)."""
import collections, random, sys, sqlite3
sys.path.insert(0, "../src")
from config import SCAN_DB, CORPUS_DB
from read_tables import EARLIER
from pathlib import Path
R = [l.rstrip("\n").split("\t") for l in open("../planning/batch2_kinds.tsv")]
db = sqlite3.connect(f"file:{SCAN_DB}?mode=ro", uri=True); db.execute("attach ? as c", (f"file:{CORPUS_DB}?mode=ro",))
grids = collections.defaultdict(dict)
for r, p, g, a, w in db.execute("select p.rel_path,p.page_num,p.grids>0 and p.grid_words>=.1*p.words,k.aligned_table_rows,p.words from pages p join c.canonical_pages k using(rel_path,page_num)"): grids[r][p] = (g, a, w)
kinds = {r: k for k, g, n, r in R}
have = lambda r, p: (EARLIER / Path(r).with_suffix("") / f"page-{p:03d}.html").exists()
c = collections.Counter(); by = collections.defaultdict(list)
for r, k in kinds.items():
    for p, (g, a, w) in grids[r].items():
        o = have(r, p); t = "table" if g or o else "aligned" if a >= 5 else "text"
        c[t, "docling" if o else "-", "drawn" if g else "-"] += 1; by[k, t].append((r, p))
print(*c.items(), sep="\n")
seen = {tuple(l.split("\t")[:2]) for l in open("../planning/batch2_sample_tuning.txt")}; random.seed(41); out = []
for (k, t), v in sorted(by.items()):
    n = {"table": 24, "aligned": 5, "text": 6}[t]; random.shuffle(v); docs = collections.Counter()
    for r, p in v:
        if docs[r] < 2 and n and (r, str(p)) not in seen: docs[r] += 1; n -= 1; out.append((r, p, k, t))
open("../planning/batch2_sample.txt", "w").write("".join("\t".join(map(str, x)) + "\n" for x in out)); print(len(out), collections.Counter(x[3] for x in out))
