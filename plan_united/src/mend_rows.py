"""Mistakes in table rows that the spec check found on passed pages (harness/runs/spec-check), put right from the lines and places in the PDF. No AI.

    mend(t, words, page) -> (table, faults)     faults: the mistake is there but can't be put right, so the page needs the model

    merged      one printed cell covers two columns, ours has the text in the first and nothing in the second     -> "<<"
    several     several services with an amount beside each stand in one row, with no line between them          -> a row for each amount
    group       a heading is joined to the label of its first row                                                 -> a row of its own
    side        two labels side by side are mixed in one cell                                                     -> two cells
    tail        one printed row was cut in two                                                                    -> one row
"""
import re
from collections import Counter

from page_html import LEFT, UP
from read_pymupdf import _cell
from table_review import place, toks

_real = lambda c: c not in ("", LEFT, UP)  # noqa: E731
_AMOUNT = re.compile(r"\$\s?\d|\d+(?:\.\d+)?\s?%|covered in full|not covered|no charge|included|incluido|cubierto|sin cargo", re.I)
_BULLET = re.compile(r"[•·●▪◦\uf0b7o]$|[•·●▪◦\uf0b7]")


def drawn_boxes(page):
    """(filled or framed cells, horizontal lines) of the page."""
    boxes, lines = [], []
    if len(page.get_cdrawings()) > 3000:
        return boxes, lines
    for d in page.get_drawings():
        for i in d["items"]:
            if i[0] == "re":
                r = i[1]
                if r.width > 15 and r.height > 7:
                    boxes.append((r.x0, r.y0, r.x1, r.y1))
                if r.width > 15:
                    lines += [((r.y0 + r.y1) / 2, r.x0, r.x1)] if r.height < 3 else [(r.y0, r.x0, r.x1), (r.y1, r.x0, r.x1)]
            elif i[0] == "l" and abs(i[1].y - i[2].y) < 1 and abs(i[1].x - i[2].x) > 15:
                lines.append((i[1].y, min(i[1].x, i[2].x), max(i[1].x, i[2].x)))
    return boxes, lines


def _whole(ws):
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


def _hull(ws):
    return min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws)


def _bag(rows):
    return Counter(toks(" ".join(c for r in rows for c in r if _real(c))))


def _places(t, words):
    rows = t["rows"]
    _, got, _, _, _ = place(rows, words, t["box"], False)
    got = {k: _whole(v) for k, v in got.items() if v}
    n = len(rows[0])
    starts = []
    for c in range(n):
        xs = sorted(min(w[0] for w in ws) for (r, k), ws in got.items() if k == c and _real(rows[r][c]))
        starts.append(xs[0] if xs else None)
    return got, starts


def merged(t, words, boxes, lines):
    rows, n = [list(r) for r in t["rows"]], len(t["rows"][0])
    got, starts = _places(t, words)
    done = 0
    for r, row in enumerate(rows):
        for c in range(1, n):
            if row[c] != "" or starts[c] is None:
                continue
            k = next((k for k in range(c - 1, -1, -1) if row[k] != LEFT), None)
            if k is None or not _real(row[k]) or (r, k) not in got:
                continue
            x0, y0, x1, y1 = _hull(got[r, k])
            if x1 > starts[c]:
                row[c] = LEFT  # the text itself runs over into the next column
                done += 1
                continue
            mine = [b for b in boxes if b[0] - 3 <= x0 and b[2] + 3 >= x1 and b[1] - 3 <= y0 and b[3] + 3 >= y1 and b[3] - b[1] < 4 * (y1 - y0) + 40]
            if mine:
                b = min(mine, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
                if b[2] > starts[c] + 15 and abs(b[0] - x0) < 25:
                    row[c] = LEFT
                    done += 1
                continue
            # no filled cells: the pieces of the line under the row
            under = [l for l in lines if y1 - 3 <= l[0] <= y1 + 25 and -3 <= x0 - l[1] <= 16]
            if under:
                y = min(l[0] for l in under)
                pieces = [l for l in under if l[0] - y < 1.5]
                others = [l for l in lines if t["box"][1] <= l[0] <= t["box"][3] and abs(l[1] - pieces[0][1]) < 3 and l[2] < starts[c] + 3]
                if others and all(l[2] > starts[c] + 15 for l in pieces):  # elsewhere in this table the same line stops before the next column
                    row[c] = LEFT
                    done += 1
    return ({**t, "rows": rows} if done else t), done


def tails(t, words, lines):
    """Rows with no line above them, in a table that draws a line above its rows; and the last line of a cell taken for a row."""
    rows, n = t["rows"], len(t["rows"][0])
    if len(rows) < 3:
        return t, 0
    got, _ = _places(t, words)
    hull = {r: _hull([w for (a, _), ws in got.items() if a == r for w in ws]) for r in {a for a, _ in got}}

    def ruled(r):
        """Is there a line between this row and the one above, over the last cell it fills?"""
        k = max(c for c in range(n) if _real(rows[r][c]))
        if (r, k) not in got:
            return None
        x0, y0, x1, _ = _hull(got[r, k])
        above = [h[3] for a, h in hull.items() if a < r]
        size = got[r, k][0][3] - got[r, k][0][1]
        return any(y0 - 1.2 * size <= y <= y0 + 0.35 * size and a - 3 <= x0 and b + 3 >= x1 for y, a, b in lines) if above else None

    seen = {r: ruled(r) for r in range(1, len(rows)) if any(map(_real, rows[r]))}
    has_lines = sum(v is True for v in seen.values()) >= 2 and sum(v is True for r, v in seen.items() if _real(rows[r][0]) or n > 1 and _real(rows[r][1])) >= 0.7 * max(1, sum(v is not None for r, v in seen.items() if (_real(rows[r][0]) or n > 1 and _real(rows[r][1])) and not re.match(r"[a-zà-ÿ(]", next(c for c in rows[r] if _real(c)))))
    count = {r: sum(map(_real, rows[r])) for r in seen}
    full = [r for r in seen if count[r] == max(count.values(), default=0) and seen[r] is not None]
    has_lines = has_lines or len(full) >= 2 and all(seen[r] for r in full)  # every complete row has a line above it
    out, done = [], 0
    for r, row in enumerate(rows):
        filled = [c for c in range(n) if _real(row[c])]
        if out and r > 1 and filled and (not _real(row[0]) or has_lines and _real(out[-1][0]) and re.match(r"[a-zà-ÿ(]", row[0]) and seen.get(r) is False):
            above = out[-1]
            goes_on = len(filled) == 1 and filled[0] and re.match(r"[a-zà-ÿ(]", row[filled[0]]) and _real(above[filled[0]]) and not re.search(r"[.!?:;]$", above[filled[0]])
            open_ = any(row[c] == "" and _real(above[c]) for c in range(1, n))
            no_line = has_lines and seen.get(r) is False and open_ and any(_real(above[c]) for c in filled) and not (_AMOUNT.match(row[filled[0]]) and len(filled) > 1 and _real(above[filled[0]]))
            if goes_on or no_line:
                out[-1] = [f"{a} {c}" if _real(a) and _real(c) else c if _real(c) and a != LEFT else a for a, c in zip(above, row)]
                if _bag([out[-1]]) == _bag([above, row]):
                    done += 1
                    continue
                out[-1] = above
        out.append(list(row))
    return ({**t, "rows": out} if done else t), done


def _split(t, words, r, cuts, got):
    """Row r cut at heights; every word goes to the piece it stands in."""
    row, n = t["rows"][r], len(t["rows"][0])
    ends = [*cuts, float("inf")]
    cells = {c: got.get((r, c), []) for c in range(n) if _real(row[c])}
    x0, _, x1, _ = t["box"]
    y0, y1 = min(w[1] for ws in cells.values() for w in ws), max(w[3] for ws in cells.values() for w in ws)
    marks = [w for w in words if not toks(w[4]) and x0 <= w[0] <= x1 and y0 <= (w[1] + w[3]) / 2 <= y1]  # place() leaves bullets out
    left = {c: min(w[0] for w in ws) for c, ws in cells.items() if ws}
    for m in marks:
        near = [c for c in left if left[c] - 25 <= m[0]]
        if near and m[:5] not in {w[:5] for w in cells[max(near)]}:
            cells[max(near)] = [*cells[max(near)], m]
    out = []
    for a, b in zip(ends, ends[1:]):
        out.append([_cell([w for w in cells[c] if a <= (w[1] + w[3]) / 2 < b]) if c in cells else (row[c] if not out else UP if row[c] == UP or c and row[c] == LEFT and False else row[c]) for c in range(n)])
    return out


def several(t, words):
    """Amounts that each stand level with the start of a service in the label column."""
    rows, n = t["rows"], len(t["rows"][0])
    got, _ = _places(t, words)
    out, done, faults = [], 0, []
    for r, row in enumerate(rows):
        values = [c for c in range(1, n) if _real(row[c])]
        if r and values and _real(row[0]) and (r, 0) in got and len(_AMOUNT.findall(row[values[0]])) >= 2:
            label = _lines(got[r, 0])
            size = label[0][1][0][3] - label[0][1][0][1]
            steps = sorted(b[0] - a[0] for a, b in zip(label, label[1:]))
            lead = steps[0] if steps else size
            all_words = [w for w in words if t["box"][0] <= w[0]]
            bullet = lambda y, ws: any(_BULLET.match(w[4]) and abs((w[1] + w[3]) / 2 - y) < 0.5 * size and 0 < ws[0][0] - w[0] < 30 for w in all_words)  # noqa: E731
            begins = [label[0][0]] + [b[0] for a, b in zip(label, label[1:]) if b[0] - a[0] > lead + 2.5 or bullet(*b) or b[1][0][8 - 1] and not a[1][0][8 - 1]]
            beside = []
            for y in begins:
                level = [[ws for q, ws in _lines(got[r, c]) if abs(q - y) < 4] for c in values if (r, c) in got]
                if level and all(l and _AMOUNT.match(" ".join(w[4] for w in l[0])) for l in level):
                    beside.append(y)
            def named(y):
                """What starts here is a service of its own, not a note to the one above it."""
                stop = min([b for b in begins if b > y], default=float("inf"))
                text = " ".join(w[4] for q, ws in label if y <= q < stop for w in ws)
                return bullet(*next(l for l in label if l[0] == y)) or not (re.match(r"[(a-zà-ÿ]|(?i:(?:pre-?|prior )?authorization|autorización|preautorización|se requiere|however|you |your |our |usted |su )", text) or text.rstrip().endswith("."))
            beside = [y for k, y in enumerate(beside) if not k or named(y)]
            if len(beside) >= 2:
                cuts = [min(label[0][0], *(_lines(got[r, c])[0][0] for c in values if (r, c) in got)) - size, *(y - 0.55 * size for y in beside[0 if beside[0] != label[0][0] else 1:])]
                new = _split(t, words, r, cuts, got)
                loose = [x for x in new if not any(_real(c) for c in x[1:])]
                if _bag(new) == _bag([row]) and all(_real(x[0]) for x in new) and not loose[1:]:
                    out += new
                    done += 1
                    continue
                faults.append(f"row {r + 1} holds {len(beside)} services with an amount each")
        out.append(row)
    return ({**t, "rows": out} if done else t), done, faults


def groups(t, words):
    """A heading over several rows, joined to the first of them: the amounts stand beside a later line, set in under the heading or no longer bold."""
    rows, n = t["rows"], len(t["rows"][0])
    if n < 2:
        return t, 0
    got, _ = _places(t, words)
    out, done = [], 0
    for r, row in enumerate(rows):
        values = [c for c in range(1, n) if _real(row[c]) and (r, c) in got]
        if r and values and _real(row[0]) and (r, 0) in got and LEFT not in row[1:2]:
            label = _lines(got[r, 0])
            size = label[0][1][0][3] - label[0][1][0][1]
            tops = [_lines(got[r, c])[0][0] for c in values]
            k = next((k for k, (y, _) in enumerate(label) if abs(y - tops[0]) < 5), None)
            if k and k <= 5 and max(tops) - min(tops) < 5:
                set_in = label[k][1][0][0] - label[0][1][0][0] > 5
                lighter = all(w[7] for _, ws in label[:k] for w in ws) and not label[k][1][0][7]
                gap = tops[0] - label[k - 1][0]
                if set_in and (lighter or gap > 1.05 * size) or lighter and tops[0] - label[k - 1][0] > 1.35 * size:
                    new = _split(t, words, r, [label[0][0] - size, label[k][0] - 0.55 * size], got)
                    if _bag(new) == _bag([row]) and _real(new[0][0]) and _real(new[1][0]) and not re.match(r"[a-zà-ÿ]", new[1][0]):
                        out += [[new[0][0], *[LEFT if n == 2 else ""] * (n - 1)], new[1]]
                        done += 1
                        continue
        out.append(row)
    return ({**t, "rows": out} if done else t), done


def side_by_side(t, words, boxes):
    """Two labels side by side in the first cell: a column more."""
    rows, n = t["rows"], len(t["rows"][0])
    got, _ = _places(t, words)
    parts, faults = {}, []
    for r, row in enumerate(rows):
        ws = got.get((r, 0))
        if not ws or not _real(row[0]) or row[1] in (LEFT, UP) or len(_lines(ws)) < 2:
            continue
        size = ws[0][3] - ws[0][1]
        spans = []
        for w in sorted(ws, key=lambda w: w[0]):
            if spans and w[0] - spans[-1][1] < 0.9 * size:
                spans[-1][1] = max(spans[-1][1], w[2])
                spans[-1][2].append(w)
            else:
                spans.append([w[0], w[2], [w]])
        if len(spans) != 2 or min(len(_lines(s[2])) for s in spans) < 2:
            continue
        a, b = spans
        if abs(_lines(a[2])[0][0] - _lines(b[2])[0][0]) > 4 or not any(re.search(r"[^\W\d_]{3}", w[4]) for w in a[2]):
            continue
        parts[r] = (_cell(a[2]), _cell(b[2]))
    if not parts:
        return t, 0, []
    new = []
    for r, row in enumerate(rows):
        if r in parts:
            new.append([*parts[r], *row[1:]])
        else:
            new.append([row[0], UP if row[0] == UP else LEFT if _real(row[0]) else "", *row[1:]])
    if _bag(new) != _bag(rows):
        return t, 0, ["two labels side by side in one cell"]
    return {**t, "rows": new}, len(parts), faults


def mend(t, words, page, rtl=False):
    if rtl or len(t["rows"][0]) < 2:
        return t, []
    boxes, lines = drawn_boxes(page)
    notes, faults = Counter(), []
    was = _bag(t["rows"])
    t, k = tails(t, words, lines)
    notes["tail"] += k
    t, k, f = side_by_side(t, words, boxes)
    notes["side"] += k
    faults += f
    t, k, f = several(t, words)
    notes["several"] += k
    faults += f
    t, k = groups(t, words)
    notes["group"] += k
    t, k = merged(t, words, boxes, lines)
    notes["merged"] += k
    if _bag(t["rows"]) != was:
        faults.append("words lost while mending rows")
    if sum(notes.values()):
        t = {**t, "mended": {k: v for k, v in notes.items() if v}}
    return t, faults


def lone_row(page, blocks, words):
    """A page whose only table row is a label beside its text, in cells that the PDF draws: the last row of a table from the page before."""
    solid = [b for b in blocks if b["type"] not in ("footer", "figure", "watermark")]
    if len(solid) < 2 or any(b["type"] == "table" for b in solid) or not all(b.get("box") for b in solid):
        return blocks
    label, rest = solid[0], solid[1:]
    x = label["box"][2]
    if label["type"] == "table" or len(label["text"]) > 70 or any(b["box"][0] < x + 5 for b in rest) or abs(label["box"][1] - rest[0]["box"][1]) > 5 or label["box"][3] - label["box"][1] < 0:
        return blocks
    boxes, lines = drawn_boxes(page)
    down = [(i[1].x, min(i[1].y, i[2].y), max(i[1].y, i[2].y)) for d in page.get_drawings() for i in d["items"] if i[0] == "l" and abs(i[1].x - i[2].x) < 1]
    down += [((i[1].x0 + i[1].x1) / 2, i[1].y0, i[1].y1) for d in page.get_drawings() for i in d["items"] if i[0] == "re" and i[1].width < 3 and i[1].height > 8]
    down += [(e, b[1], b[3]) for b in boxes for e in (b[0], b[2])]
    top, end = label["box"][1], max(b["box"][3] for b in solid)
    between = any(x - 2 <= v[0] <= rest[0]["box"][0] + 2 and v[1] <= top + 4 and v[2] >= top + 8 for v in down)
    if not between:
        return blocks
    text = "\n".join(f"{b['marker']} {b['text']}" if b.get("marker") else b["text"] for b in rest)
    row = {"type": "table", "text": "", "size": 10, "rows": [[label["text"], text]], "box": [label["box"][0], top, max(b["box"][2] for b in solid), end], "verdict": "correct", "why": [], "from": "lone row",
           "how": "one drawn row, from the table on the page before", "id": label["id"]}
    k = blocks.index(label)
    return [row if b is label else b for i, b in enumerate(blocks) if i <= k or b not in rest]
