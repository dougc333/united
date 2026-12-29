"""Main language of every batch 2 document. No AI. Writes planning/batch2_languages.csv; only English and mixed documents go on (the person, 2026-12-25: "forget the spanish")."""
import csv
import sqlite3
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import pymupdf

from config import HOME, PDFS
from hard_languages import DIRECTORY, by_name, of_text


def one(rel):
    with pymupdf.open(PDFS.parent / rel) as d:
        c = Counter(of_text(d[k].get_text()) for k in range(0, len(d), max(1, len(d) // 25)))
    c.pop("unclear", None)
    name = by_name(rel)
    if DIRECTORY.search(rel) and name == "English?":
        return rel, "English", dict(c)
    if name == "other?" and c.get("English", 0) <= 0.5 * sum(c.values()):
        return rel, "other", dict(c)
    if not c:
        return rel, {"Spanish": "Spanish", "other?": "other"}.get(name, "unclear"), {}
    top, n = c.most_common(1)[0]
    return rel, top if n >= 0.7 * sum(c.values()) else "mixed", dict(c)


if __name__ == "__main__":
    db = sqlite3.connect(f"file:{HOME / 'out_batch2/run.db'}?mode=ro", uri=True)
    pages = dict(db.execute("select rel_path,count(*) from pages group by 1"))
    hard = Counter(r["rel_path"] for r in csv.DictReader(open(HOME / "planning/hard_pages.csv", encoding="utf-8-sig")))
    with ProcessPoolExecutor(8) as pool:
        found = list(pool.map(one, pages, chunksize=8))
    with open(HOME / "planning/batch2_languages.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["rel_path", "language", "pages", "hard_pages", "directory", "pages_seen"])
        w.writerows((r, l, pages[r], hard[r], "yes" if DIRECTORY.search(r) else "", c) for r, l, c in found)
    for l in ("English", "Spanish", "mixed", "other", "unclear"):
        mine = [r for r, x, _ in found if x == l]
        print(l, len(mine), "documents", sum(pages[r] for r in mine), "pages", sum(hard[r] for r in mine), "hard;", "with hard pages:", sum(hard[r] > 0 for r in mine), "directories:", sum(bool(DIRECTORY.search(r)) for r in mine))
    print("mixed/unclear:", [(r.rsplit("/")[-1][:40], c) for r, l, c in found if l in ("mixed", "unclear")][:25])
