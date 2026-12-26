"""Which documents belong to which phase, from what is really on their pages (planning/scan.db).

    python pick.py      prints the count of documents and pages in each group

A page is "text" when it has 25 words or more, no drawn table holding 15% of its words, no form fields and no chart.
A document is "text" (phase 1) when at least 80% of its worded pages are text and at most 10% hold tables.
"""
import sqlite3
from functools import cache

from config import CORPUS_DB, SCAN_DB

GRID = "(p.grids > 0 and p.grid_words >= 0.15 * p.words)"
# The older scan counts rows of aligned words. That also fires on two-column text, so it only counts where that scan saw a table too.
ALIGNED = "(k.aligned_table_rows >= 5 and k.route_category = 'native_tables')"
PAGES = f"""select p.rel_path, count(*) pages, sum(p.words >= 25) worded,
    sum(p.words >= 25 and not {GRID} and not {ALIGNED} and p.widgets = 0 and k.has_kff_ey_figure = 0) text,
    sum({GRID} or {ALIGNED}) tables, sum(k.has_kff_ey_figure) figures, sum(p.widgets > 0) forms
    from pages p join c.canonical_pages k using (rel_path, page_num) group by 1"""


def _db():
    db = sqlite3.connect(f"file:{SCAN_DB}?mode=ro", uri=True)
    db.execute("attach ? as c", (f"file:{CORPUS_DB}?mode=ro",))
    return db


def group(pages, worded, text, tables, figures, forms):
    if not worded:
        return "no words"
    if text >= 0.8 * worded and tables <= 0.1 * worded:
        return "text"
    if tables >= 0.5 * worded:
        return "tables"
    if figures >= 0.5 * worded:
        return "figures"
    if forms >= 0.5 * worded:
        return "forms"
    return "half text" if text >= 0.5 * worded else "mixed"


@cache
def groups():
    db = _db()
    first = {r for r, in db.execute("select rel_path from c.documents where is_canonical_doc = 1 and error is null")}
    return {r: (group(*n), n) for r, *n in db.execute(PAGES) if r in first}


def documents(phase):
    """Documents of one group, shortest first."""
    return [r for r, (g, n) in sorted(groups().items(), key=lambda x: (x[1][1][0], x[0])) if g == phase]


def pages_of(rel_path):
    """Every page that isn't blank. Pages repeated from another document stay in, so each document is whole."""
    return [p for p, in _db().execute("select page_num from c.page_occurrences join c.documents using (doc_id) where rel_path = ? and kind not like '%blank%' order by 1", (rel_path,))]


if __name__ == "__main__":
    total = {}
    for g, n in groups().values():
        t = total.setdefault(g, [0] * 7)
        for i, x in enumerate([1, *n]):
            t[i] += x or 0
    print(f"{'group':10} {'documents':>9} {'pages':>7} {'text':>7} {'tables':>7} {'figures':>7} {'forms':>6}")
    for g, t in sorted(total.items(), key=lambda x: -x[1][1]):
        print(f"{g:10} {t[0]:9} {t[1]:7} {t[3]:7} {t[4]:7} {t[5]:7} {t[6]:6}")
    print("phase 1 pages, with repeated ones:", sum(len(pages_of(r)) for r in documents("text")))
