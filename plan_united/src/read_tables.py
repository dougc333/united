"""The table route for batch 2, code only: every table of a page from two sources, and the better one of each kept.

    drawn    the grid the PDF draws (PyMuPDF finds the lines; the words are put in by where they stand)
    docling  the earlier Docling page in united/table-extraction (structure only; it was made without looking at the lines)

table_review.review() judges each against the places of the printed words. Where both describe the same table:
    they agree             -> two independent readers say the same: "agree"
    one is right           -> that one
    both right, different  -> the finer one, if the coarser one has several rows or columns in one cell; else the drawn one
    none is right          -> the page needs the model
"""
import re
from collections import Counter
from pathlib import Path

import lxml.html
import pymupdf

from page_html import LEFT, UP
from blocks import segments_of
from read_pymupdf import _cell, drawn_tables, logical, words_on
import mend_rows
from table_review import hull, lines_on, place, review, toks

EARLIER = Path("/Users/dc/united/table-extraction/colab-md")  # read only
_flat = lambda s: re.sub(r"[\W_]+", "", s or "").casefold()  # noqa: E731


def earlier_docling(rel_path, page_no):
    """Tables of the earlier Docling page as rows with merged marks. None: the page was never read."""
    f = EARLIER / Path(rel_path).with_suffix("") / f"page-{page_no:03d}.html"
    if not f.exists():
        return None
    out = []
    for t in lxml.html.parse(str(f)).getroot().iter("table"):
        grid = {}
        for i, tr in enumerate(t.iter("tr")):
            j = 0
            for c in tr:
                if c.tag not in ("td", "th"):
                    continue
                while (i, j) in grid:
                    j += 1
                for a in range(int(c.get("rowspan") or 1)):
                    for b in range(int(c.get("colspan") or 1)):
                        grid[i + a, j + b] = LEFT if b else UP if a else " ".join(" ".join(c.itertext()).split())
                j += int(c.get("colspan") or 1)
        if grid:
            n, m = 1 + max(i for i, _ in grid), 1 + max(j for _, j in grid)
            out.append(tidy([[grid.get((i, j), "") for j in range(m)] for i in range(n)]))
    return [r for r in out if len(r) >= 2 and len(r[0]) >= 2]


def tidy(rows):
    """Without rows and columns that hold nothing."""
    real = lambda c: c and c not in (LEFT, UP)  # noqa: E731
    rows = [r for r in rows if any(real(c) for c in r)]
    keep = [j for j in range(max(map(len, rows), default=0)) if any(real(r[j]) for r in rows)]
    return [[r[j] for j in keep] for r in rows]


def ruled_tables(page, words):
    """Tables with lines between the rows only, and columns that show by where the text starts. A line that begins at the second
    column means the cell in the first one goes on."""
    H = {}
    drawings = page.get_drawings() if len(page.get_cdrawings()) < 3000 else []
    bands = [(it[1], d["fill"]) for d in drawings if d.get("fill") and d["type"] == "f" for it in d["items"] if it[0] == "re" and it[1].height > 4 and it[1].width > 20]
    joined = [(a.y1, a.x0) for a, f in bands for b, g in bands if a is not b and f == g and abs(a.y1 - b.y0) < 1 and abs(a.x0 - b.x0) < 2 and abs(a.x1 - b.x1) < 2] if len(bands) < 600 else []
    for d in drawings:
        for it in d["items"]:
            if it[0] == "l" and abs(it[1].y - it[2].y) < 1:
                segs = [(it[1].y, min(it[1].x, it[2].x), max(it[1].x, it[2].x))]
            elif it[0] == "re" and it[1].width > 20 and it[1].height < 0.6 * page.rect.height:
                r = it[1]
                segs = [((r.y0 + r.y1) / 2, r.x0, r.x1)] if r.height < 3 else [(r.y0, r.x0, r.x1), (r.y1, r.x0, r.x1)]
            else:
                continue
            if it[0] == "re" and d["type"] == "f" and it[1].height >= 3:  # an edge between two bands of one color is no line
                segs = [s for s in segs if not any(abs(s[0] - y) < 1 and abs(s[1] - x) < 2 for y, x in joined)]
            for y, a, b in segs:
                H.setdefault(round(y / 2), []).append((y, a, b))
    lines = []
    for k in sorted(H):  # pieces on one height become one line
        for y, a, b in sorted(H[k], key=lambda s: s[1]):
            if lines and abs(lines[-1][0] - y) < 2.5 and a <= lines[-1][2] + 4 and b >= lines[-1][1] - 4:
                lines[-1] = [lines[-1][0], min(a, lines[-1][1]), max(b, lines[-1][2])]
            else:
                lines.append([y, a, b])
    lines = [l for l in lines if l[2] - l[1] > 0.2 * page.rect.width]
    groups = []
    for l in lines:
        g = next((g for g in groups if abs(g[-1][2] - l[2]) < 6), None)
        g.append(l) if g else groups.append([l])
    out = []
    for g in groups:
        left, right = min(l[1] for l in g), max(l[2] for l in g)
        g = [l for l in g if l[2] - l[1] > 0.4 * (right - left)]
        if len(g) < 3:
            continue
        rows, parts = [], []
        for a, b in zip(g, g[1:]):
            inside = [w for w in words if left - 2 <= (w[0] + w[2]) / 2 <= right + 2 and a[0] < (w[1] + w[3]) / 2 < b[0]]
            if inside:
                if not rows:  # a heading row with no line above it: text that starts where the columns start
                    top = _heading_above(words, a, inside, left, right)
                    if top:
                        rows.append(([min(w[1] for w in top) - 1, left, right], top, a[0]))
                rows.append((a, inside, b[0]))
            elif b[0] - a[0] > 8:  # white between two tables
                parts.append(rows)
                rows = []
        out += [t for part in [*parts, rows] if len(part) >= 2 and (t := _by_starts(part, left, right))]
    return out


def _heading_above(words, line, below, left, right):
    above = sorted((w for w in words if left - 2 <= (w[0] + w[2]) / 2 <= right + 2 and w[3] <= line[0] + 2), key=lambda w: -w[3])
    size = max(w[3] - w[1] for w in below)
    top, y = [], line[0]
    for w in above:
        if y - w[3] > 1.1 * size or len(top) > 40:
            break
        top.append(w)
        y = min(y, w[1])
    if not top or y < line[0] - 7 * size:
        return []

    def strips(ws):
        out = []
        for w in sorted(ws, key=lambda w: w[0]):
            if out and w[0] - out[-1][1] < 0.6 * size:
                out[-1][1] = max(out[-1][1], w[2])
            else:
                out.append([w[0], w[2]])
        return out
    a, b = strips(top), strips(below)
    return top if len(a) >= 2 and sum(any(abs(s[0] - t[0]) < size for t in b) for s in a) >= 2 else []


def _by_starts(rows, left, right):
    """One ruled table: columns from where the text of each row starts."""
    bottom, rows = rows[-1][2], [r[:2] for r in rows]
    size = sorted(w[3] - w[1] for _, ws in rows for w in ws)[sum(len(ws) for _, ws in rows) // 2]
    while len(rows) > 2 and max(w[3] - w[1] for w in rows[0][1]) > 1.35 * size and max(w[2] for w in rows[0][1]) - min(w[0] for w in rows[0][1]) > 0.5 * (right - left):
        rows = rows[1:]  # the page's title between a line and the table
    cut = []
    for line, ws in rows:  # "Doctor's office visit" set over "Primary care provider  $0 copay" with no line between them is a row of its own
        level = []
        for w in sorted(ws, key=lambda w: w[3]):
            if level and w[3] - level[-1][0] < 0.5 * size:
                level[-1][1].append(w)
            else:
                level.append([w[3], [w]])
        middle = left + 0.3 * (right - left)
        k = next((k for k, (_, l) in enumerate(level) if max(w[0] for w in l) > middle and min(w[0] for w in l) < middle and any(b[0] - a[2] > 1.5 * size for a, b in zip(sorted(l), sorted(l)[1:]))), 0)
        first = [w for _, l in level[:k] for w in l]
        if 1 <= k <= 3 and line[1] <= left + 15 and max(w[2] for w in first) < left + 0.5 * (right - left) and level[k][0] - level[k - 1][0] > 1.45 * size:
            cut += [(line, first), ([level[k][0] - 1.2 * size, left, right], [w for _, l in level[k:] for w in l])]
        else:
            cut.append((line, ws))
    rows = cut
    strips = []
    for _, ws in rows:
        row = []
        for w in sorted(ws, key=lambda w: w[0]):
            if row and (w[0] - row[-1][1] < 0.6 * size or w[0] - row[-1][1] < 2.5 * size and not any(re.search(r"\w", x[4]) for x in row[-1][2])):
                row[-1][1] = max(row[-1][1], w[2]); row[-1][2].append(w)
            else:
                row.append([w[0], w[2], [w]])
        strips.append(row)
    starts = []
    for x in sorted([s[0] for r in strips for s in r] + [l[1] + 5 for l, _ in rows if l[1] > left + 15]):
        if starts and x - starts[-1][-1] < 0.8 * size:
            starts[-1].append(x)
        else:
            starts.append([x])
    cols = [s[0] for s in starts if len(s) >= 2]
    if len(cols) < 2 or len(cols) > 14:
        return None
    for i in range(1, len(rows)):
        x = rows[i][0][1]
        if x > left + 15:
            keep = lambda s: s[0] >= x - 4  # noqa: E731
            up = [s for s in strips[i] if not keep(s) and s[1] < x + 4]
            j = i - 1
            while j and rows[j][0][1] > x - 4:
                j -= 1
            for s in up:
                mate = next((t for t in strips[j] if t[0] < x - 4 and t[1] < x + 4 and abs(t[0] - s[0]) < 40), None)
                if mate:
                    mate[2] += s[2]
                    mate[0], mate[1] = min(mate[0], s[0]), max(mate[1], s[1])
                    strips[i].remove(s)
    table = []
    for (line, _), row in zip(rows, strips):
        cells, held = [""] * len(cols), {}
        for a, b, ws in row:
            j = max([k for k, c in enumerate(cols) if c <= a + 2] or [0])
            if j + 1 < len(cols) and cols[j + 1] - a < 0.35 * (b - a) and (j + 2 == len(cols) or b <= cols[j + 2]):
                j += 1  # centered over its column
            held.setdefault(j, []).extend(ws)
            cells[j] = _cell(held[j])
            for k in range(j + 1, len(cols)):
                if b > cols[k] + 0.5 * size:
                    cells[k] = LEFT
        for k, c in enumerate(cols):
            if not cells[k] and table and line[1] > c + 0.8 * size:
                cells[k] = UP
        table.append(cells)
    for k in range(len(cols) - 1, 0, -1):  # a column that only holds centered titles over other columns is none
        real = [r for r in table if r[k] and r[k] not in (LEFT, UP)]
        if real and k + 1 < len(cols) and all(r[k + 1] == LEFT and not r[k - 1] for r in real):
            for r in real:
                r[k - 1], r[k] = r[k], LEFT
    indent = [0] * len(table)
    k = 1
    while k < len(cols):  # text set in a little, under a heading or beside an icon, is the same column
        real = lambda c: c and c not in (LEFT, UP)  # noqa: E731
        if cols[k] - cols[k - 1] < 6 * size and len(cols) > 2 and not any(real(r[k]) and real(r[k - 1]) for r in table) and not any(l[1] > cols[k - 1] + size and abs(l[1] - cols[k]) < size for l, _ in rows):
            for i, r in enumerate(table):
                if real(r[k]):
                    r[k - 1], indent[i] = r[k], 1 if k == 1 else indent[i]
                elif r[k] == UP and not real(r[k - 1]):
                    r[k - 1] = UP
                del r[k]
            del cols[k]
        else:
            k += 1
    indent = [n for n, r in zip(indent, table) if any(c and c not in (LEFT, UP) for c in r)]
    table = tidy(table)
    if len(table) <= 4 and sum(bool(c) and c not in (LEFT, UP) for r in table for c in r) < 0.55 * sum(map(len, table)):
        return None  # blanks to fill in
    return {"rows": table, "indent": indent, "box": [left, rows[0][0][0], right, bottom]} if len(table) >= 2 and len(table[0]) >= 2 else None


def find_box(rows, words):
    """Where a table of the earlier page stands: the hull of cells whose words stand next to each other in one place only."""
    flat = [(t, w) for w in words for t in toks(w[4])]
    at = {}
    for i, (t, _) in enumerate(flat):
        at.setdefault(t, []).append(i)
    boxes, seen = [], Counter(tuple(toks(c)) for r in rows for c in r)
    for r in rows:
        for c in r:
            ts = toks(c) if c not in (LEFT, UP) else []
            hits = [i for i in at.get(ts[0], []) if [t for t, _ in flat[i:i + len(ts)]] == ts] if ts else []
            if len(hits) == 1 and seen[tuple(ts)] == 1:
                boxes.append(hull([w for _, w in flat[hits[0]:hits[0] + len(ts)]]))
    if len(boxes) < 3:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def cell_faults(rows, got):
    """Drawn cells that hold more than one row or column: lines that are not drawn. got: words by cell, from place()."""
    out = []
    for r in range(len(rows)):
        lines = {}
        for (i, c), ws in got.items():
            if i != r:
                continue
            ys = []
            for w in sorted(ws, key=lambda w: w[3]):
                if not ys or w[3] - ys[-1][0] > 0.5 * (w[3] - w[1]):
                    ys.append([w[3], []])
                ys[-1][1].append(w)
            lines[c] = [(y, sorted(l, key=lambda w: w[0])) for y, l in ys]
            # a white strip down the cell through three lines in a row
            gaps = [max([(b[0] - a[2], a[2], b[0]) for a, b in zip(l, l[1:]) if b[0] - a[2] > 1.6 * (a[3] - a[1]) and re.search(r"\w", a[4])], default=None) for _, l in lines[c]]
            for k in range(len(gaps) - 2):
                if all(gaps[k:k + 3]) and min(g[2] for g in gaps[k:k + 3]) - max(g[1] for g in gaps[k:k + 3]) > 4:
                    out.append(f"row {r + 1}, column {c + 1} holds two columns")
                    break
        lists = [l for l in lines.values() if len(l) >= 2 and all(re.fullmatch(r"\W*(yes|no|none|s[ií]|n/?a|[$\d.,%]+)\W*", " ".join(w[4] for w in x), re.I) for _, x in l)]
        if any(a is not b and len(a) == len(b) and all(abs(y - z) < 2 for (y, _), (z, _) in zip(a, b)) for a in lists for b in lists):
            out.append(f"row {r + 1} holds {len(lists[0])} rows")  # "Yes / Yes" beside "Yes / No"
        for c, l in lines.items():  # a cell merged over n rows whose n lines stand level with those rows
            n = 1
            while r + n < len(rows) and rows[r + n][c] == UP:
                n += 1
            if n >= 3 and len(l) == n:
                level = [min((w[3] for (i, k), ws in got.items() if i == r + j and k != c and rows[r + j][k] not in (LEFT, UP) for w in ws), default=None) for j in range(n)]
                if all(y is not None and abs(y - l[j][0]) < 3 for j, y in enumerate(level)):
                    out.append(f"row {r + 1}, column {c + 1} holds {n} rows")
        many = [l for l in lines.values() if len(l) >= 4]
        if len(many) >= 2:  # the same number of lines side by side, with room between them in the short column
            value = lambda x: re.fullmatch(r"\W*(yes|no|none|s[ií]|n/?a|not covered|no charge|[$\d.,%]+( copay| coinsurance)?)\W*", " ".join(w[4] for w in x), re.I)  # noqa: E731
            short = [l for l in many if sum(bool(value(x)) for _, x in l) >= 0.7 * len(l)]
            for a in short:
                for b in many:
                    if a is not b and len(a) >= 4 and sum(any(abs(y - z) < 2 for z, _ in b) for y, _ in a) == len(a) and len(b) <= 1.3 * len(a):
                        out.append(f"row {r + 1} holds about {len(a)} rows")
                        break
                else:
                    continue
                break
    return out


def same(a, b):
    """The two tables have the same cells in the same columns, spaces and empty cells aside."""
    f = lambda t: Counter((_flat(c)) for r in t for c in r if c not in (LEFT, UP) and _flat(c))  # noqa: E731
    x, y = f(a), f(b)
    n = max(sum(x.values()), sum(y.values()), 1)
    return sum((x & y).values()) / n


def judge(rows, box, words, page, rtl):
    v, why, placed = review(rows, box, words, page, rtl)
    cells, got, stream, _, _ = place(rows, words, box, rtl)
    faults = cell_faults(rows, got) if v in ("correct", "unsure") else []
    where = [round(x, 1) for x in hull([w for ws in got.values() for w in ws])] if got else box
    return {"rows": rows, "box": where, "verdict": "wrong" if faults else v, "why": (why + faults)[:6], "placed": round(placed, 2), "cells": len(cells)}


def refill(rows, box, words, page, rtl):
    """The earlier page's cells with the words of the PDF, since Docling's own are out of order at times."""
    _, got, _, _, _ = place(rows, words, box, rtl)
    out = [list(r) for r in rows]
    on_page = {t for w in words for t in toks(w[4])}
    for r, row in enumerate(rows):
        for c, x in enumerate(row):
            if (r, c) not in got and x not in (LEFT, UP) and toks(x) and not on_page & set(toks(x)):
                out[r][c] = ""  # a watermark
    for (r, c), ws in got.items():
        whole = {}
        for w in ws:
            w = w[-1][1] if isinstance(w[-1], tuple) and w[-1][0] == "part of" else w
            whole[w[:5]] = w
        text = _cell(list(whole.values()))
        if Counter(toks(text)) == Counter(toks(rows[r][c])):
            out[r][c] = text
    return out


def over(a, b):
    r, s = pymupdf.Rect(a), pymupdf.Rect(b)
    return abs(r & s) / max(1, min(abs(r), abs(s)))


def with_heading(t, words):
    """A drawn table and the heading row printed above its first line, if there is one."""
    x0, y0, x1, _ = t["box"]
    first = [w for w in words if x0 <= (w[0] + w[2]) / 2 <= x1 and y0 <= (w[1] + w[3]) / 2 <= y0 + 60]
    top = _heading_above(words, [y0, x0, x1], first, x0, x1) if first else []
    n = len(t["rows"][0])
    if not top or any(c in (LEFT, UP) for c in t["rows"][0]):
        return t
    starts = []  # where each column starts, from the words of the first rows
    _, got, _, _, _ = place(t["rows"], words, t["box"], False)
    for c in range(n):
        xs = [min(w[0] for w in ws) for (_, k), ws in got.items() if k == c]
        if not xs:
            return t
        starts.append(min(xs))
    cells = [[] for _ in range(n)]
    for w in top:
        cells[max([k for k, x in enumerate(starts) if x <= (w[0] + w[2]) / 2] or [0])].append(w)
    if sum(map(bool, cells)) < 2 or sum(map(bool, cells)) < 0.6 * n:
        return t
    return {**t, "rows": [[_cell(c) for c in cells], *t["rows"]], "box": [x0, round(min(w[1] for w in top) - 1, 1), x1, t["box"][3]]}


def set_in(t, words):
    """1 for each row whose label starts further right than the labels of the other rows: it belongs to the label above it."""
    rows = t["rows"]
    _, got, _, _, _ = place(rows, words, t["box"], False)
    xs = [min((w[0] for w in got.get((r, 0), [])), default=None) for r in range(len(rows))]
    value = [x for x, r in zip(xs, rows) if x is not None and any(c not in ("", LEFT, UP) for c in r[1:])]
    if not value:
        return [0] * len(rows)
    base = min(value)
    return [int(x is not None and 5 < x - base < 40 and r[0] not in ("", LEFT, UP)) for x, r in zip(xs, rows)]


def cut_short(t, lines):
    """The lines of a ruled table go on to the right of it: it is only part of a table."""
    x0, y0, x1, y1 = t["box"]
    return sum(abs(a - x1) < 5 and b > x1 + 20 and y0 - 3 <= y <= y1 + 3 for y, a, b in lines) >= 2


def join_tails(rows):
    """Docling makes a row of its own out of a cell's last line at times."""
    out = []
    for r in rows:
        full = [k for k, c in enumerate(r) if c]
        if len(out) > 1 and len(full) == 1 and full[0] and re.match(r"[a-zà-ÿ(]", r[full[0]]) and out[-1][full[0]] not in ("", LEFT, UP):
            out[-1][full[0]] += " " + r[full[0]]
        else:
            out.append(list(r))
    return out


_BULLET = re.compile(r"[•·●▪◦\uf0b7]")
_AMOUNT = re.compile(r"\$[\d,.]+|\d+%(?: coinsurance)?|(?:not )?covered|\$[\d,.]+ copay(?:ment)?|none|yes|no", re.I)


def _whole(ws):
    """Printed words again, where place() had cut one in parts."""
    out = {}
    for w in ws:
        w = w[-1][1] if isinstance(w[-1], tuple) and w[-1][0] == "part of" else w
        out[w[:5]] = w
    return list(out.values())


def _lines(ws):
    out = []
    for w in sorted(ws, key=lambda w: (w[1] + w[3]) / 2):
        y = (w[1] + w[3]) / 2
        if out and abs(out[-1][0] - y) < 0.45 * (w[3] - w[1]):
            out[-1][1].append(w)
        else:
            out.append([y, [w]])
    return [(y, sorted(ws, key=lambda w: w[0])) for y, ws in out]


def split_rows(t, words):
    """Rows that hold two or more printed rows with no line between them.

    a) "Medicare-covered | $0 copay" on the first line of a merged cell, with bullets that run over both columns below it
    b) a list of bullets with an amount beside each one
    """
    rows, n = t["rows"], len(t["rows"][0])
    _, got, _, _, _ = place(rows, words, t["box"], False)
    x0, y0, x1, y1 = t["box"]
    inside = [w for w in words if x0 - 2 <= (w[0] + w[2]) / 2 <= x1 + 2 and y0 - 2 <= (w[1] + w[3]) / 2 <= y1 + 2]
    starts = [min((w[0] for (r, k), ws in got.items() for w in ws if k == c and rows[r][c] not in (LEFT, UP) and r), default=None) for c in range(n)]
    out = []
    for r, row in enumerate(rows):
        mine = [w for (a, _), ws in got.items() if a == r for w in ws]
        if not mine or None in starts:
            out.append(row)
            continue
        top, end = min(w[1] for w in mine), max(w[3] for w in mine)
        band = [w for w in inside if top - 1 <= (w[1] + w[3]) / 2 <= end + 1]
        col = lambda w: max([k for k, x in enumerate(starts) if x - 4 <= w[0]] or [0])  # noqa: E731
        made = None
        for c in range(n - 1):
            if row[c] in ("", LEFT, UP) or row[c + 1] != LEFT:
                continue
            here = _lines([w for w in band if starts[c] - 4 <= w[0] and (c + 2 >= n or w[0] < starts[c + 2] - 4)])
            first = here[0][1] if here else []
            gap = next((i for i in range(1, len(first)) if abs(first[i][0] - starts[c + 1]) < 4 and first[i][0] - first[i - 1][2] > 12), None)
            bullets = [y for y, ws in here[1:] if _BULLET.match(ws[0][4])]
            if gap and bullets and not _BULLET.match(first[0][4]):
                tall = first[0][3] - first[0][1]
                upper, lower = [row[k] if k < c else "" for k in range(n)], [UP if x and x != LEFT and k < c else x for k, x in enumerate(row)]
                for k in range(c, n):  # each cell has its own list, and the lists need not start at the same height
                    if row[k] not in ("", LEFT, UP):
                        far = next((j for j in range(k + 1, n) if row[j] != LEFT), n)
                        own = _whole(got.get((r, k)) or []) or [w for w in band if k <= col(w) < far]
                        for m in [w for w in band if not re.search(r"\w", w[4]) and w[:5] not in {o[:5] for o in own}]:  # place() leaves out bullets and dashes
                            beside = [w for w in band if abs(w[1] + w[3] - m[1] - m[3]) < 0.6 * tall and re.search(r"\w", w[4])]
                            near = min(beside, key=lambda w: (w[0] < m[0] if _BULLET.match(m[4]) else 0, abs(w[0] - m[2]) if w[0] > m[0] else abs(m[0] - w[2])), default=None)
                            if near and near[:5] in {o[:5] for o in own}:
                                own.append(m)
                        starts_at = [y for y, ws in _lines(own) if _BULLET.match(ws[0][4])]
                        cut = min(starts_at) - 0.6 * tall if starts_at else end + 5
                        for j in range(k, far):
                            upper[j] = _cell([w for w in own if (w[1] + w[3]) / 2 < cut and min(max(col(w), k), far - 1) == j])
                        lower[k] = _cell([w for w in own if (w[1] + w[3]) / 2 >= cut])
                made = [upper, lower]
                break
        full = [k for k in range(n) if row[k] not in ("", LEFT, UP)]
        if not made and len(full) >= 2 and LEFT not in row and UP not in row[full[1]:]:
            label = full[0]
            sides = {k: _lines([w for w in band if col(w) == k]) for k in full}
            values = sides[full[1]]
            names = [y for y, ws in sides[label] if _BULLET.match(ws[0][4])]
            beside = lambda k: [next((ws for q, ws in sides[k] if abs(q - y) < 4), None) for y in names]  # noqa: E731
            if len(names) >= 2 and all(ws and _AMOUNT.fullmatch(" ".join(w[4] for w in ws)) for ws in beside(full[1])) and all(None not in beside(k) for k in full[1:]) and all(q < names[0] or q > names[-1] or any(abs(q - y) < 4 for y in names) for k in full[1:] for q, _ in sides[k]):
                tall = values[0][1][0][3] - values[0][1][0][1]
                below = [q for k in full[1:] for q, _ in sides[k] if q > names[-1] + 4]
                after = [min([y, *below]) for y, ws in sides[label] if y > names[-1] and ws[0][0] < next(w for q, w in sides[label] if q == names[-1])[0][0] + 3]  # text below the list, not set in like it
                cuts = [y - 0.6 * tall for y in names] + ([after[0] - 0.6 * tall] if after else [])
                if cuts[0] > min(sides[k][0][0] for k in full):
                    cuts = [top - 1] + cuts
                made = []
                for a, z in zip(cuts, cuts[1:] + [end + 5]):
                    made.append([_cell([w for w in band if a <= (w[1] + w[3]) / 2 < z and col(w) == k]) if k in full else (row[k] if not made or row[k] == "" else UP) for k in range(n)])
        out += made or [row]
    if len(out) == len(rows) or Counter(toks(" ".join(c for x in out for c in x if c not in (LEFT, UP)))) != Counter(toks(" ".join(c for x in rows for c in x if c not in (LEFT, UP)))):
        return t
    return {**t, "rows": out}


def without_prose(t, words):
    """A table drawn around text: the long text goes back to the page, and what stands above and below it are tables of their own."""
    rows = t["rows"]
    long_ = [r for r, x in enumerate(rows) if r > 1 and len(x[0].split()) >= 100 and all(c == LEFT for c in x[1:])]
    if not long_ or t["from"] != "ruled":  # where the PDF draws the cell's own box, long text belongs in it
        return [t]
    _, got, _, _, _ = place(rows, words, t["box"], False)
    r = long_[0]
    ws = got.get((r, 0)) or []
    if not ws:
        return [t]
    x0, y0, x1, y1 = t["box"]
    a, b = min(w[1] for w in ws), max(w[3] for w in ws)
    out = [{**t, "rows": rows[:r], "box": [x0, y0, x1, a - 1]}]
    if any(sum(c not in ("", LEFT, UP) for c in x) >= 2 for x in rows[r + 1:]):
        out += without_prose({**t, "rows": rows[r + 1:], "box": [x0, b + 1, x1, y1]}, words)
    return out


_ROW_OF_AMOUNTS = re.compile(r"(?:(?:^|(?<=\s))(?:\$\d[\d,.]*|\d+(?:\.\d+)?%)(?:\s+|$)){3,}")


_CHART = re.compile(r"(?:(?:^|(?<=\s))\d{1,3}(?:\.\d+)?(?:\s+|$)){8,}")  # the numbers along a chart's bars and axis


def finish(t, words, page):
    out = []
    parts = without_prose(split_rows(t, words), words)
    joined = next((c for p in parts for r in p["rows"] for c in r if c not in (LEFT, UP) and _ROW_OF_AMOUNTS.search(c)), None)
    joined = joined or next((c for p in parts for r in p["rows"] for c in r if c not in (LEFT, UP) and _CHART.search(c)), None)
    if joined:
        return [{**t, "verdict": "wrong", "why": [f"one cell holds the amounts of several rows: {joined[:60]}"]}]
    for p in parts:
        if p["rows"] is t["rows"]:
            return [t]
        j = judge(p["rows"], p["box"], words, page, False)
        if j["verdict"] not in ("correct", "list"):
            return [{**t, "verdict": "wrong", "why": ["rows without a line between them, or text inside the table: " + (j["why"] or ["?"])[0]]}]
        out.append({**p, **j, "how": t["how"] + ", then split"})
    return out


_VALUE = re.compile(r"\$\s?\d|\d\s?%|^(?:included|incluido|(?:not |no )?covered|no charge|sin cargo|yes|no|s[ií]|none|n/a)\b", re.I)


def amount_tables(words, taken):
    """Labels with their amounts at one edge beside them, and no lines drawn at all: "Baggage Loss    $250 per item"."""
    free = [w for w in words if not any(b[0] - 1 <= (w[0] + w[2]) / 2 <= b[2] + 1 and b[1] - 1 <= (w[1] + w[3]) / 2 <= b[3] + 1 for b in taken)]
    rows = []
    for g in segments_of(free) if free else []:
        mid = (g["top"] + g["bottom"]) / 2
        if rows and abs(rows[-1][0] - mid) < 0.4 * g["size"]:
            rows[-1][1].append(g)
        else:
            rows.append((mid, [g]))
    runs = []
    for mid, gs in rows:
        gs = sorted(gs, key=lambda g: g["left"])
        pair = len(gs) >= 2 and "marker" not in gs[1] and len(gs[0]["text"]) <= 90 and re.search(r"[^\W\d_]{2}", gs[0]["text"]) and not _VALUE.match(gs[0]["text"]) \
            and all(_VALUE.search(g["text"]) and len(g["text"]) <= 90 for g in gs[1:]) and all(b["left"] - a["right"] > a["size"] for a, b in zip(gs, gs[1:]))
        last = runs[-1] if runs else None
        if pair and last and last["open"] and len(last["rows"][-1]) == len(gs) and mid - last["mid"] < 2.6 * gs[0]["size"] and all(abs(a["left"] - b["left"]) < 3 for a, b in zip(last["rows"][-1][1:], gs[1:])):
            last["rows"].append(gs)
            last["mid"] = mid
        elif pair:
            runs.append({"rows": [gs], "mid": mid, "open": True})
        elif last:
            last["open"] = False
    long_ = [r for r in runs if len(r["rows"]) >= 3]
    edges = [[g["left"] for g in r["rows"][0][1:]] for r in long_]
    out = []
    for r in runs:  # a single pair counts when it stands at the edges of a longer table on the page
        if r in long_ or any(len(e) == len(r["rows"][0]) - 1 and all(abs(x - g["left"]) < 3 for x, g in zip(e, r["rows"][0][1:])) for e in edges):
            ws = [w for gs in r["rows"] for g in gs for w in g["words"]]
            cells = [[" ".join(filter(None, [g.get("marker") if k else None, g["text"]])) for k, g in enumerate(gs)] for gs in r["rows"]]
            out.append({"rows": cells, "box": [min(w[0] for w in ws) - 1, min(w[1] for w in ws), max(w[2] for w in ws) + 1, max(w[3] for w in ws)], "headed": False})
    return out


def amounts_apart(blocks):
    """An amount that is read away from the text it is printed beside."""
    alone = re.compile(r"\$\s?[\d,.]+|\d+(?:\.\d+)?\s?%")
    for i, b in enumerate(blocks):
        if b["type"] in ("table", "footer", "watermark", "figure") or not b.get("box") or not alone.fullmatch(b["text"].strip()):
            continue
        beside = [o for o in blocks if o is not b and o["type"] != "table" and o.get("box") and o["box"][2] <= b["box"][0] + 1 and o["box"][1] - 3 <= (b["box"][1] + b["box"][3]) / 2 <= o["box"][3] + 3]
        if beside and (not i or not any(o is blocks[i - 1] for o in beside)):
            return b["text"].strip()
    return None


def tables(page_pdf, rel_path, page_no):
    """(tables to use, was there an earlier Docling page). A table whose verdict is not correct or list needs the model."""
    with pymupdf.open(page_pdf) as doc:
        page = doc[0]
        words = logical(words_on(page)[0])
        found = [judge(t["rows"], t["box"], words, page, False) | {"box": t["box"], "from": "drawn"} for t in (with_heading(t, words) for t in drawn_tables(page, words))]
        found += [judge(t["rows"], t["box"], words, page, False) | {"box": t["box"], "from": "ruled", "indent": t["indent"]} for t in ruled_tables(page, words)]
        _, flat = lines_on(page, page.rect)
        for t in found:
            if t["from"] == "ruled" and cut_short(t, flat):
                t["verdict"], t["why"] = "wrong", ["the lines go on to the right: only part of a table"]
        before = earlier_docling(rel_path, page_no)
        for rows in map(join_tails, before or []):
            box = find_box(rows, words)
            j = judge(rows, box, words, page, False)
            if j["box"]:
                r = pymupdf.Rect(j["box"]) | pymupdf.Rect(box or j["box"])
                j = judge(refill(rows, r, words, page, False), r, words, page, False)
                found.append(j | {"box": [round(x, 1) for x in r], "from": "docling"})
    good = lambda t: t["verdict"] in ("correct", "list")  # noqa: E731
    first = {"drawn": 0, "ruled": 1, "docling": 2}
    for t in found:  # the lines and Docling say the same: a line that seems to cut a cell is an underline or a shade
        if t["verdict"] == "wrong" and t["from"] == "drawn" and all("drawn line" in w for w in t["why"]) and any(o["from"] == "docling" and same(t["rows"], o["rows"]) >= 0.97 for o in found):
            t["verdict"] = "correct"
    out, left = [], sorted(found, key=lambda t: (not good(t), first[t["from"]]))
    while left:
        t = left[0]
        mates = [o for o in left[1:] if over(t["box"], o["box"]) > 0.5]
        right = [o for o in mates if good(o) and good(t)]
        agree = [o for o in right if same(t["rows"], o["rows"]) >= 0.97]
        how = f"{t['from']} only" if not mates else "none right" if not good(t) else f"{t['from']} agrees with {agree[0]['from']}" if agree else f"{t['from']} right, the others wrong" if not right else f"{t['from']} kept, {right[0]['from']} differs"
        if right and not agree:
            finer = max(right, key=lambda o: o["cells"])
            if sum(o["from"] == "drawn" and good(o) and over(o["box"], finer["box"]) > 0.9 for o in found) >= 2 and finer["from"] == "ruled":
                finer = t  # two drawn tables, and the text between them, are not one table
            size_of = lambda b: abs(pymupdf.Rect(b))  # noqa: E731
            if finer["cells"] > 1.15 * t["cells"] and (finer["from"] != "docling" or size_of(finer["box"]) > 1.3 * size_of(t["box"])):
                t, how = finer, f"{finer['from']} is finer than {t['from']}"
        out.append(t | {"how": how})
        left = [o for o in left if o is not t and over(t["box"], o["box"]) <= 0.5]
    with pymupdf.open(page_pdf) as doc:
        out = [p for t in out for p in (finish(t, words, doc[0]) if good(t) else [t])]
        for i, t in enumerate(out):
            if good(t):
                new, faults = mend_rows.mend(t, words, doc[0])
                if "mended" in new and not faults:
                    j = judge(new["rows"], new["box"], words, doc[0], False)
                    faults = [] if j["verdict"] in ("correct", "list") else [f"after mending: {(j['why'] or ['?'])[0]}"]
                    out[i] = {**new, "cells": j["cells"]}
                if faults:
                    out[i] = {**t, "verdict": "wrong", "why": faults}
    for t in amount_tables(words, [t["box"] for t in out]):
        out.append({"verdict": "correct", "why": [], "placed": 1.0, "cells": sum(map(len, t["rows"])), "from": "edges", "how": "no lines: amounts at one edge", **t})
    return [{"type": "table", "text": "", "size": 10, **t, "indent": set_in(t, words) if good(t) else None} for t in sorted(out, key=lambda t: t["box"][1])], before is not None
