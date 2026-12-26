"""Runs read_tables on the sample. Writes batch2_try.jsonl."""
import json, sys, time, collections, tempfile, os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, "../src")
import pymupdf
from config import PDFS
def look(l):
    r, p, k, t = l; p = int(p); t0 = time.time()
    import read_tables, read_pymupdf, checks
    from page_html import page_html
    f = Path(tempfile.gettempdir()) / f"b2_{os.getpid()}.pdf"
    try:
        with pymupdf.open(PDFS.parent / r) as d, pymupdf.open() as o:
            o.insert_pdf(d, from_page=p - 1, to_page=p - 1); o.save(f)
        T, had = read_tables.tables(f, r, p)
        use = [x for x in T if x["verdict"] in ("correct", "list")]
        b = read_pymupdf.read(f, use); c = checks.check(f, page_html(b, "t", p), b)
        return {"rel_path": r, "page": p, "kind": k, "what": t, "had": had, "tables": T, "fail": c["fail"], "missing": c["missing"][:8], "extra": c["extra"][:8], "misplaced": len(c["misplaced"]), "s": round(time.time() - t0, 2)}
    except Exception as e:
        import traceback
        return {"rel_path": r, "page": p, "kind": k, "what": t, "error": traceback.format_exc()[-500:], "tables": [], "fail": ["error"], "s": 0}
if __name__ == "__main__":
    L = [l.rstrip("\n").split("\t") for l in open("../planning/batch2_sample.txt")]
    with ProcessPoolExecutor(7) as ex: R = list(ex.map(look, L, chunksize=2))
    open("../planning/batch2_try.jsonl", "w").write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in R))
    print([x["error"] for x in R if "error" in x][:3], "seconds a page", sum(x["s"] for x in R) / len(R), max(x["s"] for x in R))
    c = collections.Counter((t["how"], t["verdict"]) for x in R for t in x["tables"]); print(*c.most_common(), sep="\n")
    good = lambda x: not x["fail"] and all(t["verdict"] in ("correct", "list") for t in x["tables"])
    for w in ("table", "aligned", "text"): v = [x for x in R if x["what"] == w]; print(w, len(v), "all right", sum(map(good, v)), collections.Counter(f for x in v for f in x["fail"]))
