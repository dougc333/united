"""The "How to enroll" page of the English enrollment kits came out empty: its words are set in the font that also draws QR codes.

read_pymupdf.hidden() now keeps spans that read as words. This reads the 138 pages again. Old files go to runs/pages_before_enroll/.

    python fix_enroll.py LIST.json     [[rel_path, page], ...]
"""
import json
import shutil
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor

from config import HOME
from run import folder_name
from run_tables import OUT, document


def again(job):
    rel, page = job
    into = OUT / folder_name(rel) / f"page-{page:03d}"
    old = HOME / "runs/pages_before_enroll" / into.parent.name / into.name
    if not old.exists():
        shutil.copytree(into, old)
    return document(rel, [page])[0]


if __name__ == "__main__":
    jobs = json.load(open(sys.argv[1]))
    with ProcessPoolExecutor(5) as pool:
        rows = list(pool.map(again, jobs))
    db = sqlite3.connect(OUT / "run.db")
    names = [c[1] for c in db.execute("pragma table_info(pages)")]
    print(names)
    for r in rows:
        db.execute("update pages set status=?, why=?, words=? where document=? and page=?", (r[3], r[4], r[7], r[0], r[1]))
    db.commit()
    print(len(rows), {s: sum(r[3] == s for r in rows) for s in {r[3] for r in rows}}, sorted({r[4] for r in rows})[:8], min(r[7] for r in rows))
