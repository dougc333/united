"""Does the PDF draw one merged cell where our table has an amount and then an empty cell?

These booklets draw edges for every cell. Two rows share the edge between them, so a wide edge proves a merged cell
only where the row on its other side has two cells of its own, or where there is no such row.
Used to confirm findings of check_spec. It reads the PDF and changes nothing.
"""


def edges_of(page):
    """[(y, x0, x1)] of the horizontal edges drawn on a page: lines, and the top and bottom of filled cells."""
    out = []
    for g in page.get_drawings():
        for i in g["items"]:
            if i[0] == "l" and abs(i[1].y - i[2].y) < 0.7:
                out.append((i[1].y, min(i[1].x, i[2].x), max(i[1].x, i[2].x)))
            elif i[0] == "re":
                out += [(y, i[1].x0, i[1].x1) for y in (i[1].y0, i[1].y1)]
    return [e for e in out if e[2] - e[1] > 30]


def drawn(page, edges, label, amount, split_above, split_below, box=None, edge_of=None):
    """"one cell", "own cell" (the empty cell is drawn as a cell of its own), or None where it cannot be told."""
    right, said = max((e[2] for e in edges), default=0), set()
    for a in page.search_for(" ".join(label.split()[:3])):
        if box and not box[1] - 3 <= a.y0 <= box[3] + 3:
            continue
        hits = [b for b in page.search_for(" ".join(amount.split()[:2])) if b.x0 > a.x0 + 60 and abs(b.y0 - a.y0) <= 14]
        if not hits:
            continue
        b = min(hits, key=lambda h: (round(h.x0 / 10), h.y0))  # the left one, where both columns say the same
        mine = [e for e in edges if -2 <= b.x0 - e[1] <= 14]  # edges that start where this cell starts
        over, under = [e[0] for e in mine if e[0] < b.y0 + 3], [e[0] for e in mine if e[0] > b.y1 - 3]
        wide = {}
        for side, ys, pick in (("above", over, max), ("below", under, min)):
            if ys:
                y = pick(ys)
                wide[side] = any(e[2] > right - 6 for e in mine if abs(e[0] - y) < 1.2)
        if wide.get("above") and split_above or wide.get("below") and split_below:
            said.add("one cell")
        elif edge_of and edge_of in wide:  # the page draws each edge for one side only, and we know which
            said.add("one cell" if wide[edge_of] else "own cell")
        elif False in wide.values():
            said.add("own cell")
    return said.pop() if len(said) == 1 else None
