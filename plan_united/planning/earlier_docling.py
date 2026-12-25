"""How good is the earlier Docling page HTML (united/table-extraction/colab-md)? Compares words and table cells with what the PDF prints.
Reads only. Writes earlier_docling.jsonl: [rel_path, page, words printed, share lost, share added, tables]."""
import collections, json, os, random, re, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, "../src")
import pypdfium2, lxml.html, checks
ROOT = "/Users/dc/united/"; OLD = ROOT + "table-extraction/colab-md/"
def look(job):
    r, p = job
    try:
        d = pypdfium2.PdfDocument(ROOT + r); t = d[p - 1].get_textpage().get_text_range()
        h = lxml.html.parse(OLD + r[:-4] + f"/page-{p:03d}.html").getroot(); b = h.find("body")
        for s in list(b.iter("style", "script")): s.drop_tree()
        a, o = collections.Counter(checks.words(t)), collections.Counter(checks.words(" ".join(b.itertext())))
        n = sum(a.values())
        return [r, p, n, round(sum((a - o).values()) / max(1, n), 3), round(sum((o - a).values()) / max(1, n), 3), len(list(b.iter("table")))]
    except Exception as e:
        return [r, p, -1, repr(e)[:150], 0, 0]
if __name__ == "__main__":
    import pick
    have = collections.defaultdict(set)
    for a, _, b in os.walk(OLD + "pdfs"):
        for f in b:
            if f.endswith(".html"): have[a.replace(OLD, "")].add(int(re.findall(r"\d+", f)[0]))
    names = {}
    for a, _, b in os.walk(ROOT + "pdfs"):
        for f in b:
            if f.lower().endswith(".pdf"): r = os.path.join(a, f).replace(ROOT, ""); names[r[:-4]] = r
    g = {r: x[0] for r, x in pick.groups().items()}
    jobs, total = [], collections.Counter()
    for d, s in have.items():
        r = names.get(d)
        if not r: total["no pdf"] += len(s); continue
        k = g.get(r, "duplicate or other"); 
        try: want = set(pick.pages_of(r))
        except Exception: want = set()
        total[k + ", all pages"] += len(want); total[k + ", have"] += len(want & s); total[k + ", docs"] += 1
        jobs += [(k, r, p) for p in want & s]
    print(len(have), total)
    random.seed(1); by = collections.defaultdict(list)
    for k, r, p in jobs: by[k].append((r, p))
    pickd = [(k, j) for k, v in by.items() for j in random.sample(v, min(250, len(v)))]
    with ProcessPoolExecutor(4) as ex, open("earlier_docling.jsonl", "w") as out:
        res = collections.defaultdict(list)
        for (k, _), x in zip(pickd, ex.map(look, [j for _, j in pickd], chunksize=8)): res[k].append(x); out.write(json.dumps([k, *x]) + "\n")
    for k, v in res.items():
        ok = [x for x in v if x[2] >= 0]
        w = [x for x in ok if x[2] >= 5]
        print(k, len(v), "errors", len(v) - len(ok), "| lost<=2% and added<=2%:", sum(x[3] <= .02 and x[4] <= .02 for x in w), "of", len(w), "| lost<=5%:", sum(x[3] <= .05 for x in w), "| with tables", sum(x[5] > 0 for x in w))
        if len(v) > len(ok): print("  ", [x for x in v if x[2] < 0][0])
