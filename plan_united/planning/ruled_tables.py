"""Compares the earlier Docling tables with the grid the PDF itself draws (lines and boxes). Free, reads only.
Each page gets one class:
  same          Docling's cells equal the drawn grid's
  code can fix  they differ, and the drawn grid is clean, so the table can be rebuilt from the lines without AI
  AI needed     they differ, or there is nothing drawn to compare with, and no clean grid
Writes ruled_tables.jsonl."""
import collections, json, os, random, re, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, "../src")
import pymupdf, lxml.html
from earlier_docling import ROOT, OLD
from table_structure import grid
sq = lambda s: re.sub(r"[\W_]+", "", s or "").lower()
def docling(r, p):
    h = lxml.html.parse(OLD + r[:-4] + f"/page-{p:03d}.html").getroot().find("body")
    out = []
    for t in h.iter("table"):
        g = {}
        for a, b, rs, cs, toks in grid(t): g[a, b] = (sq(" ".join(toks)), rs, cs)
        if g: out.append((max(k[0] for k in g) + 1, max(k[1] + v[2] for k, v in g.items()), g))
    return out
def drawn(page):
    out = []
    for t in page.find_tables().tables:
        cells = [[sq(c) for c in row] for row in t.extract()]
        if t.row_count < 2 or t.col_count < 2: continue
        x0, y0, x1, y1 = t.bbox; boxes = [c for row in t.rows for c in row.cells if c]
        inside = [w for w in page.get_text("words") if x0 <= (w[0] + w[2]) / 2 <= x1 and y0 <= (w[1] + w[3]) / 2 <= y1]
        cut = sum(not any(b[0] - 3 <= w[0] and w[2] <= b[2] + 3 and b[1] - 3 <= (w[1] + w[3]) / 2 <= b[3] + 3 for b in boxes) for w in inside)
        out.append((t.row_count, t.col_count, cells, len(inside), cut, t.bbox))
    return out
def look(job):
    g, r, p = job
    try:
        page = pymupdf.open(ROOT + r)[p - 1]; D = docling(r, p); L = drawn(page)
        nwords = len(page.get_text("words"))
        a = collections.Counter(v[0] for t in D for v in t[2].values() if v[0]); b = collections.Counter(c for t in L for row in t[2] for c in row if c)
        cells = max(sum(a.values()), sum(b.values()), 1); same = sum((a & b).values()) / cells
        cols = sorted(t[1] for t in D), sorted(t[1] for t in L); rows = sum(t[0] for t in D), sum(t[0] for t in L)
        # a clean drawn grid: no word crosses a line, and it covers what Docling calls tables
        clean = bool(L) and sum(t[4] for t in L) <= .005 * sum(t[3] for t in L) and sum(map(len, b.elements())) >= .93 * sum(map(len, a.elements()))
        k = "same" if same >= .97 and cols[0] == cols[1] else "code can fix" if clean else "AI needed"
        return [g, r, p, k, round(same, 3), cols, rows, clean, nwords]
    except Exception as e: return [g, r, p, "error", repr(e)[:200]]
if __name__ == "__main__":
    import pick
    jobs = [x[:3] for x in map(json.loads, open("earlier_docling.jsonl")) if x[6] and os.path.exists(ROOT + x[1])]
    # 600 more pages of table documents, picked at random
    have, tot = [], collections.Counter()
    for r, (g, _) in pick.groups().items():
        if g != "tables": continue
        d = OLD + r[:-4]
        if not os.path.isdir(d): continue
        want = set(pick.pages_of(r)); ps = [int(re.findall(r"\d+", f)[0]) for f in os.listdir(d) if f.endswith(".html")]
        have += [("tables, new", r, p) for p in ps if p in want]
    dl = lambda r: bool(re.search(r"pdl|drug|formulary|pharmacy", r, re.I))
    print("table pages with earlier output", len(have), "of them drug lists", sum(dl(r) for _, r, _ in have))
    random.seed(7); non = [j for j in have if not dl(j[1])]
    jobs += random.sample([j for j in have if dl(j[1])], 400) + random.sample(non, min(400, len(non)))
    with ProcessPoolExecutor(5) as ex: R = list(ex.map(look, jobs, chunksize=6))
    open("ruled_tables.jsonl", "w").write("".join(json.dumps(x) + "\n" for x in R))
    for g in sorted({x[0] for x in R}):
        for n, f in ("drug lists", dl), ("other", lambda r: not dl(r)):
            v = [x for x in R if x[0] == g and f(x[1])]
            if v: print(f"{g:20}{n:11}{len(v):5}", dict(collections.Counter(x[3] for x in v)))
