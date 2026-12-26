"""Compare each finding with its PDF page, without a model. Gives (verdict, how, page that is wrong).

verdict: "real" (our table differs from the PDF), "rule's mistake" (the table is as printed) or "not settled".
Every test here was first compared by eye with a few pages; see runs/spec-check/summary.md.
"""
import re

from table_harness.pipelines.drawn_cells import drawn, edges_of

LEFT = "<<"
MARKS = ("", LEFT, "^^")


def _split(rows, i):
    """The row beside this one is known to have two amount cells of its own (or there is none, or it is only a heading)."""
    if not 0 <= i < len(rows):
        return True
    r = rows[i]
    return r[-1] not in MARKS and r[-2] not in MARKS or all(c in MARKS for c in r[1:])


def _edge_side(page, edges, rows, box):
    """Is the edge between two rows drawn for the row above it ("below" its text) or for the row under it ("above")?

    Told by neighbours whose cells we know: one merged across both columns, the other with two amounts.
    """
    votes = set()
    right = max((e[2] for e in edges), default=0)
    for a, b in zip(rows, rows[1:]):
        known = [r[-1] == LEFT and r[-2] not in MARKS or None if r[-1] in MARKS else False if r[-2] not in MARKS else None for r in (a, b)]
        if None in known or known[0] == known[1] or b[0] in MARKS:
            continue
        hits = [h for h in page.search_for(" ".join(b[0].split()[:3])) if box[1] <= h.y0 <= box[3]]
        if len(hits) != 1:
            continue
        near = [e for e in edges if -12 <= e[0] - hits[0].y0 <= 2 and e[1] > hits[0].x1 - 60 and e[1] > hits[0].x0 + 20]
        if near:
            is_wide = any(e[2] > right - 6 and e[1] < right - 200 for e in near)
            votes.add("below" if is_wide == known[0] else "above")
    return votes.pop() if len(votes) == 1 else None


def merged_cell(page, rows, i, box):
    r = rows[i]
    label = next(c for c in r if c not in MARKS)
    amount = next(c for c in r[r.index(label) + 1:] if c not in MARKS)
    edges = edges_of(page)
    said = drawn(page, edges, label, amount, _split(rows, i - 1), _split(rows, i + 1), box)
    if said != "one cell":
        said = drawn(page, edges, label, amount, _split(rows, i - 1), _split(rows, i + 1), box, _edge_side(page, edges, rows, box))
    if said == "one cell":
        return "real", "the PDF draws one cell under both columns; our table has the amount in the first and nothing in the second"
    return "not settled", "the lines in the PDF do not say whether this is one cell or two"


def two_labels(page, found, box):
    if "ambulatory surgical center" in found:
        a, b = page.search_for("Ambulatory"), page.search_for("Outpatient")
        beside = any(abs(x.y0 - y.y0) < 4 and abs(x.x0 - y.x0) > 60 for x in a for y in b)
        return ("real", "two columns side by side in the PDF; our cell mixes their words") if beside else ("not settled", "")
    text = found.split(": ", 1)[1]
    names = sorted(found.split(": ", 1)[0].split(" + "), key=lambda n: text.casefold().find(n))
    second = text[len(names[0]):].split()
    top = [w for w in page.search_for(" ".join(text.split()[:3])) if box[1] - 3 <= w.y0 <= box[3] + 3]
    low = [w for w in page.search_for(" ".join(second[:2])) if box[1] - 3 <= w.y0 <= box[3] + 3]
    amounts = [w for w in page.search_for("$0") + page.search_for("%") if top and w.x0 > top[0].x0 + 100]
    level = lambda w: any(abs(w.y0 - a.y0) < 4 for a in amounts)  # noqa: E731
    pairs = [(t, l) for t in top for l in low if 5 < l.y0 - t.y0 < 70]
    if any(level(l) and not level(t) for t, l in pairs):
        return "real", "the amounts stand beside the second label; the first is a heading of its own over several rows"
    if any(level(t) for t, l in pairs):
        return "rule's mistake", "printed as one cell: the amounts stand beside the first line"
    return "not settled", ""


def starts_a_row(page, rows, i, box):
    """Does the PDF draw a line straight above this row? True, False, or None where its text cannot be found.

    The row is found by the first words of its last filled cell. The same words may stand in rows above it, so their number is counted.
    """
    tokens = lambda s: re.findall(r"\w+", s.casefold())  # noqa: E731
    k = max(n for n, c in enumerate(rows[i]) if c not in MARKS)
    want = tokens(rows[i][k])[:4]
    count = lambda ws: sum(ws[n:n + len(want)] == want for n in range(len(ws)))  # noqa: E731
    before = sum(count(tokens(r[k])) for r in rows[:i])
    words = [(t, w) for w in page.get_text("words") if box[1] - 3 <= w[1] <= box[3] + 3 for t in tokens(w[4])]
    hits = [words[n][1] for n in range(len(words)) if [t for t, _ in words[n:n + len(want)]] == want]
    left = max(h[0] for h in hits) - 25 if hits else 0  # the same words in a column further left don't count
    hits = sorted((h for h in hits if h[0] >= left), key=lambda h: h[1])
    if len(hits) != before + count(sum((tokens(r[k]) for r in rows[i:]), [])):
        return None
    x, y = hits[before][0], hits[before][1]
    return any(-3 <= y - e[0] <= 8 for e in edges_of(page) if e[1] - 2 <= x <= e[2])


def several_rows(page, rows, i, box, k, pattern):
    """Do two or more amounts of this cell stand beside the beginning of a paragraph in the first column?"""
    lines = [(l["bbox"], " ".join(s["text"] for s in l["spans"])) for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])]
    lines = [(b, s) for b, s in lines if s.strip() and box[1] - 3 <= b[1] <= box[3] + 3]
    middle = (box[0] + box[2]) / 2
    left = sorted((b[1], b[3]) for b, _ in lines if b[0] < middle - 20)
    begins = [y for n, (y, _) in enumerate(left) if n == 0 or y - left[n - 1][1] > 2]
    row_words = set(re.findall(r"\w+", rows[i][0].casefold()))
    amounts = [b[1] for b, s in lines if b[0] >= middle - 20 and re.match(pattern, s.strip(), re.I)]
    beside = sorted({y for y in begins for a in amounts if abs(a - y) < 4})
    named = [y for y in beside if any(abs(b[1] - y) < 1 and b[0] < middle - 20 and set(re.findall(r"\w+", s.casefold())) <= row_words for b, s in lines)]
    return len(named) > 1


def confirm(f, pdf, rows, box, tables_on):
    """tables_on(page): the kinds of block our result has on another page of the same document, as [(type, text)]."""
    page = pdf[f["page"] - 1]
    if f["rule"] in ("one amount missing", "no amount"):
        return (*merged_cell(page, rows, f["row"], box), f["page"])
    if f["rule"] == "several rows in one":
        many = several_rows(page, rows, f["row"], box, f["col"], r"\$\s?\d|\d+\s?%|covered in full|cubiert")
        return ("real", "each amount stands beside a service of its own in the PDF; our table has them all in one row", f["page"]) if many else ("not settled", "", f["page"])
    if f["spec"] == "snp_health_needs":
        own = starts_a_row(page, rows, f["row"], box)
        if own is None:
            return "not settled", "", f["page"]
        return ("rule's mistake", "a row of its own in the PDF, printed with an empty cell", f["page"]) if own else ("real", "the PDF draws no line above this row: it belongs to the row before it", f["page"])
    if f["rule"] == "two labels in one cell":
        return (*two_labels(page, f["found"], box), f["page"])
    if f["rule"] == "label missing or out of order":
        for p in range(f["page"] - 1, 0, -1):
            blocks = tables_on(p)
            if any(t == "table" for t, _ in blocks):
                break
            if any(t == "heading" and x == "Prerequisite Therapy Required" for t, x in blocks) and "Prerequisite Therapy Required" in " ".join(pdf[p - 1].get_text().split()):
                return "real", "the PDF prints the last row of the table on this page; ours has a heading and a paragraph", p
        return "not settled", "", f["page"]
    if f["rule"] == "does not look like an amount":
        shown = " ".join(page.get_text().split())
        same = " ".join(f["found"].split()[:8]) in shown
        return ("rule's mistake", "the PDF prints text here, no amount", f["page"]) if same else ("not settled", "", f["page"])
    return "not settled", "", f["page"]
