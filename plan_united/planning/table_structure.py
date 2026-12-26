"""Are rows and columns right in the earlier Docling tables? Finds each cell's words on the page and checks that the cells of a row
sit side by side, the cells of a column sit under each other, and no cell holds words from two rows. Free, reads only.
Writes table_structure.jsonl: [group, rel_path, page, tables, cells, cells found, wrong row, wrong column, rows merged, words missing outside header/footer]."""
import collections, json, os, re, statistics as st, sys, warnings
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, "../src")
import pymupdf, lxml.html
from earlier_docling import ROOT, OLD
norm = lambda s: re.sub(r"[^\w$%.]+", "", s).lower()
def grid(t):
    out, busy = [], {}
    for r, tr in enumerate(t.iter("tr")):
        c = 0
        for td in tr:
            if td.tag not in ("td", "th"): continue
            while (r, c) in busy: c += 1
            cs, rs = int(td.get("colspan", 1)), int(td.get("rowspan", 1))
            for i in range(rs):
                for j in range(cs): busy[r + i, c + j] = 1
            out.append((r, c, rs, cs, [w for w in map(norm, "".join(x + " " for x in td.itertext()).split()) if w])); c += cs
    return out
def find(toks, words, at):
    """All places where the cell's words stand next to each other in the PDF."""
    n = len(toks); hits = []
    for i in at.get(toks[0], []):
        if i + n <= len(words) and all(words[i + k][4] == toks[k] for k in range(n)): hits.append(words[i:i + n])
    return hits
def box(ws): return min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws)
def look(job):
    g, r, p = job
    try:
        page = pymupdf.open(ROOT + r)[p - 1]
        words = [(*w[:4], norm(w[4])) for w in page.get_text("words")]; words = [w for w in words if w[4]]
        at = collections.defaultdict(list)
        for i, w in enumerate(words): at[w[4]].append(i)
        h = lxml.html.parse(OLD + r[:-4] + f"/page-{p:03d}.html").getroot().find("body")
        for s in list(h.iter("style", "script")): s.drop_tree()
        cells = found = badrow = badcol = merged = 0; tables = list(h.iter("table"))
        for t in tables:
            G = [c for c in grid(t) if c[4]]; pos = {}
            cells += len(G)
            for c in G:
                hs = find(c[4], words, at)
                if hs: found += 1; pos[c[:2]] = (c, [box(x) for x in hs])
            sure = {k: v[1][0] for k, v in pos.items() if len(v[1]) == 1}
            rows, cols = collections.defaultdict(list), collections.defaultdict(list)
            for (a, b), bx in sure.items():
                c = pos[a, b][0]
                if c[2] == 1: rows[a].append(bx)
                if c[3] == 1: cols[b].append(bx)
            for (a, b), (c, bxs) in pos.items():
                if c[2] == 1 and len(rows[a]) > 1:
                    o = [y for y in rows[a] if y != bxs[0]] or rows[a]
                    lo, hi = min(y[1] for y in o), max(y[3] for y in o)
                    if not any(x[1] < hi and x[3] > lo for x in bxs): badrow += 1; continue
                if c[3] == 1 and len(cols[b]) > 3:
                    l, rr = st.median(y[0] for y in cols[b]), st.median(y[2] for y in cols[b])
                    if not any(x[0] < rr + 5 and x[2] > l - 5 for x in bxs): badcol += 1
        # a cell whose words cannot be found together usually holds two cells' words
            for c in G:
                if c[:2] not in pos and len(c[4]) > 1: merged += 1
        have = collections.Counter(norm(w) for w in " ".join(h.itertext()).split()); have += collections.Counter()
        H = page.rect.height; miss = collections.Counter(w[4] for w in words if .07 * H < w[1] < .9 * H); short = sum((miss - have).values())
        return [g, r, p, len(tables), cells, found, badrow, badcol, merged, short]
    except Exception as e: return [g, r, p, -1, repr(e)[:200]]
if __name__ == "__main__":
    S = [json.loads(l) for l in open("earlier_docling.jsonl")]
    jobs = [x[:3] for x in S if x[6] and os.path.exists(ROOT + x[1])]
    with ProcessPoolExecutor(5) as ex: R = list(ex.map(look, jobs, chunksize=8))
    open("table_structure.jsonl", "w").write("".join(json.dumps(x) + "\n" for x in R))
    for g in sorted({x[0] for x in R}):
        for name, f in (("drug lists", lambda r: re.search(r"pdl|drug|formulary|pharmacy", r, re.I)), ("other", lambda r: not re.search(r"pdl|drug|formulary|pharmacy", r, re.I))):
            v = [x for x in R if x[0] == g and f(x[1])]; e = [x for x in v if x[3] < 0]; v = [x for x in v if x[3] > 0 and x[4]]
            if not v: continue
            C = sum(x[4] for x in v)
            print(f"{g:20}{name:11} pages {len(v)} err {len(e)} cells {C} found {sum(x[5] for x in v)/C:.3f} wrong row {sum(x[6] for x in v)/C:.4f} wrong col {sum(x[7] for x in v)/C:.4f} not together {sum(x[8] for x in v)/C:.3f} | pages with no row/col error {sum(x[6]+x[7]==0 for x in v)} , and all together {sum(x[6]+x[7]+x[8]==0 for x in v)}, body words missing<=3 {sum(x[9]<=3 for x in v)}")
            if e: print(e[0])
