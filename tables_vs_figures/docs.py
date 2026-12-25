"""One label per United document from united_pages.jsonl, and how many mix tables and figures.   python docs.py
A document is a table (or figure) document when that kind is on at least 15% of its pages and on more pages than the other kind;
all three of the person's table reports and all three figure reports pass this. It MIXES when both kinds reach 15%."""
import collections, csv, json
from pathlib import Path
HERE = Path(__file__).parent; D = collections.defaultdict(list)
for l in (HERE / "united_pages.jsonl").read_text().splitlines():
    x = json.loads(l)
    if x["label"] != "error": D[x["rel"]].append(x)
rows, c, size, pages = [], collections.Counter(), collections.Counter(), collections.Counter()
for rel, ps in D.items():
    n = len(ps); t = sum(p["label"] in ("table", "both") for p in ps); f = sum(p["label"] in ("figure", "both") for p in ps); pic = sum(p["label"] == "picture" for p in ps)
    for p in ps: pages[p["label"]] += 1
    T, F = t >= .15 * n, f >= .15 * n
    kind = ("table" if t > f else "figure" if f > t else "tie") if T or F else "picture" if pic >= .5 * n else "text"
    c[kind, T and F] += 1; rows.append(dict(document=rel, kind=kind, mixes="yes" if T and F else "", pages_read=n, table_pages=t, figure_pages=f, picture_pages=pic, doubt=round(sum(p["doubt"] for p in ps) / n, 2)))
with open(HERE / "united_documents.csv", "w", newline="") as h: w = csv.DictWriter(h, rows[0]); w.writeheader(); w.writerows(sorted(rows, key=lambda r: (r["kind"], r["document"])))
n = len(rows); print(n, "documents", sum(pages.values()), "pages")
for k in ("table", "figure", "tie", "picture", "text"): print(f"{k:8} one kind {c[k, False]:5}   mixes {c[k, True]:5}   {100 * (c[k, False] + c[k, True]) / n:.0f}%")
m = sum(v for (k, x), v in c.items() if x); tf = sum(v for (k, x), v in c.items() if k in ("table", "figure", "tie")); print("mix both:", m, f"= {100 * m / n:.1f}% of all, {100 * m / max(1, tf):.0f}% of documents with tables or figures"); print("pages:", dict(pages))
