"""The pages of a document put back together. No AI."""
from table_harness.pipelines import join_tables
from table_harness.types import JoinResult


def run_join_document(pages, flagged=()):
    """pages: {number: blocks}. A flagged page is left out and leaves a visible gap; tables are never closed over it."""
    good = {n: b for n, b in pages.items() if n not in set(flagged)}
    found = join_tables.join(good)
    problems = join_tables.check(good, found)
    gaps = []
    for n in sorted(set(flagged)):
        before = [t for t in found if n - 1 in t["pages"] and t["block"] is not None and _touches(good, n - 1, last=True)]
        after = [t for t in found if n + 1 in t["pages"] and _touches(good, n + 1, last=False)]
        gaps.append({"page": n, "table_before": bool(before), "table_after": bool(after)})
    for t in found:
        t.pop("block", None), t.pop("wide", None)
    return JoinResult(found, gaps, problems)


def _touches(pages, n, last):
    if n not in pages:
        return False
    return join_tables._edges(pages[n])[0 if last else 1] is not None
