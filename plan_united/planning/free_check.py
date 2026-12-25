"""Phase 1 cost before spending: read every phase 1 page with PyMuPDF, run the free check, and count what will need a stronger reader."""
import json
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
import checks
import pick
import pymupdf
import read_pymupdf
from config import PDFS
from page_html import page_html
from run import _other_script


def one(job):
    rel, pages = job
    out = []
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "page.pdf"
        for p in pages:
            try:
                with pymupdf.open(PDFS.parent / rel) as doc:
                    doc.select([p - 1])
                    if doc[0].rotation:
                        doc[0].remove_rotation()
                    doc.save(f)
                b = read_pymupdf.read(f)
                r = checks.check(f, page_html(b, "t", 1), b)
                out.append([rel, p, "scan" if read_pymupdf.picture_only(f) else ", ".join(r["fail"]), round(_other_script(b), 2), r["words"]])
            except Exception as e:
                out.append([rel, p, f"error {type(e).__name__}: {e}"[:200], 0, 0])
    return out


if __name__ == "__main__":
    jobs = [(r, pick.pages_of(r)) for r in pick.documents("text")]
    jobs = [(r, ps[i:i + 40]) for r, ps in jobs for i in range(0, len(ps), 40)]
    with ProcessPoolExecutor(7) as pool:
        rows = [x for part in pool.map(one, jobs) for x in part]
    (HERE / "free_check.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(len(rows), Counter((r[2] or "passes", "other script" if r[3] > 0.03 else "latin") for r in rows).most_common(30))
