"""Reads whole test documents with the batch 2 route: policy_test/<name>.json = {page: blocks}. No AI."""
import json, sys, tempfile, os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, "../src")
import pymupdf
from config import PDFS
def one(a):
    r, p = a
    import read_tables, read_pymupdf
    f = Path(tempfile.gettempdir()) / f"pp_{os.getpid()}.pdf"
    with pymupdf.open(PDFS.parent / r) as d, pymupdf.open() as o:
        o.insert_pdf(d, from_page=p - 1, to_page=p - 1); o.save(f)
    T, _ = read_tables.tables(f, r, p)
    b = read_pymupdf.read(f, [t for t in T if t["verdict"] in ("correct", "list")])
    return p, b, sum(t["verdict"] not in ("correct", "list") for t in T)
if __name__ == "__main__":
    with ProcessPoolExecutor(7) as ex:
        for r in open("policy_test/docs.txt").read().split("\n"):
            if not r.strip(): continue
            with pymupdf.open(PDFS.parent / r) as d: n = len(d)
            R = list(ex.map(one, [(r, p) for p in range(1, n + 1)], chunksize=4))
            Path("policy_test", Path(r).stem + ".json").write_text(json.dumps({"rel_path": r, "pages": {p: b for p, b, _ in R}, "bad": {p: k for p, _, k in R if k}}, ensure_ascii=False))
            print(Path(r).stem, n, "pages", sum(b["type"] == "table" for _, bs, _ in R for b in bs), "tables,", sum(k for *_, k in R), "left for the model")
