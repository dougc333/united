"""Repairs a table that the check found wrong, where the PDF itself shows how. Code only, for any document.

    split     a drawn line stands between two texts that one cell holds: they become two cells
    bullets   two lists side by side in one cell: the left list first, then the right one, then the text below both

A repair counts only if the table then passes the same check that found it wrong, and holds the same words as before.
"""
import re
import statistics as st
from collections import Counter

from page_html import LEFT, UP
from read_pymupdf import _cell
from table_review import hull, lines_on, place, spans, toks

real = lambda c: bool(c) and c not in (LEFT, UP)  # noqa: E731


def tidy(rows):
    """Without rows and columns that hold nothing; a heading left alone in its row is no fault."""
    rows = [r for r in rows if any(real(c) for c in r)]
    keep = [j for j in range(len(rows[0]))]
    return [[r[j] for j in keep] for r in rows]


def _whole(ws):
    out = {}
    for w in ws:
        w = w[-1][1] if isinstance(w[-1], tuple) and w[-1][0] == "part of" else w
        out[w[:5]] = w
    return list(out.values())


def _with_marks(ws, words):
    """The cell's words and the bullets and dashes beside them, which place() leaves out."""
    ws = _whole(ws)
    b, have = hull(ws), {w[:5] for w in ws}
    extra = [w for w in words if w[:5] not in have and not re.search(r"\w", w[4]) and b[0] - 14 <= w[0] <= b[2] + 3 and b[1] - 2 <= (w[1] + w[3]) / 2 <= b[3] + 2]
    return ws + [m for m in extra if any(abs(w[1] + w[3] - m[1] - m[3]) < 6 and -1 <= w[0] - m[2] < 20 or abs(w[1] + w[3] - m[1] - m[3]) < 6 and -1 <= m[0] - w[2] < 6 for w in ws)]


def _cut_at(rows, got, words, page, box):
    """The first cell that a drawn line cuts into two columns: (row, column, x). The same test as in table_review.review()."""
    ws_all = [w for ws in got.values() for w in ws]
    if not ws_all:
        return None
    size = st.median(w[3] - w[1] for w in ws_all)
    v, _ = lines_on(page, box or hull(ws_all))
    for (r, c), ws in sorted(got.items()):
        b = hull(ws)
        for x, y0, y1 in v:
            left, right = [w for w in ws if w[2] <= x + 1.5], [w for w in ws if w[0] >= x - 1.5]
            if left and right and len(left) + len(right) == len(ws) and y0 <= b[1] + 0.5 * size and y1 >= b[3] - 0.5 * size:
                return r, c, x
    return None


def _wide(ws, words=()):
    """(left edge, right edge) of the widest white space inside one printed line of a cell, if it is wide."""
    lines = {}
    for w in _whole(ws):
        lines.setdefault(round((w[1] + w[3]) / 4), []).append(w)
    best = None
    for l in lines.values():
        l.sort()
        for a, b in zip(l, l[1:]):
            g = b[0] - a[2]
            if any(a[2] - 1 <= w[0] and w[2] <= b[0] + 1 and abs(w[1] + w[3] - a[1] - a[3]) < 5 and re.search(r"\w", w[4]) for w in words):
                continue
            if g > 1.6 * (a[3] - a[1]) and re.search(r"\w", a[4]) and (not best or g > best[1] - best[0]):
                best = a[2], b[0]
    return best


def spread(rows, box, words, page):
    """A cell marked as merged over several columns, with a wide white space in it where the next column begins: two cells."""
    rows, did = [list(r) for r in rows], 0
    _, got, _, _, _ = place(rows, words, box, False)
    for (r, c), ws in got.items():
        far = c + spans(rows, r, c)[0]
        gap = _wide(ws, words)
        if far == c + 1 or not gap:
            continue
        ws = _with_marks(ws, words)
        left, right = [w for w in ws if w[2] <= gap[0] + 1], [w for w in ws if w[0] >= gap[1] - 1]
        if len(left) + len(right) != len(ws):
            continue
        at = min(w[0] for w in right)
        mid = lambda k: st.median([(min(w[0] for w in v) + max(w[2] for w in v)) / 2 for (i, j), v in got.items() if j == k and i != r and spans(rows, i, j)[0] == 1] or [1e9])  # noqa: E731
        k = min(range(c + 1, far), key=lambda k: abs(mid(k) - (at + max(w[2] for w in right)) / 2))
        for j in range(c + 1, far):
            rows[r][j] = _cell(right) if j == k else LEFT if j < k else ""
        rows[r][c] = _cell(left)
        did += 1
    return rows if did else None


def split(rows, box, words, page):
    rows, did, wider = [list(r) for r in rows], 0, set()
    for _ in range(12):
        _, got, _, _, _ = place(rows, words, box, False)
        hit = _cut_at(rows, got, words, page, box)
        if not hit or hit[0] in wider:
            break
        r, c, x = hit
        parts = lambda k: [_cell([w for w in _with_marks(got[k], words) if ((w[0] + w[2]) / 2 > x) == side]) for side in (False, True)]  # noqa: E731
        a, b = parts((r, c))
        did += 1
        far = c + spans(rows, r, c)[0]
        # the column whose words start nearest to the line, among the columns this cell covers or the empty one after it
        free = [k for k in range(c + 1, len(rows[r])) if k < far or all(rows[r][j] == "" for j in range(far, k + 1))]
        starts = {k: min((min(w[0] for w in ws) for (i, j), ws in got.items() if j == k and i != r), default=None) for k in free}
        near = [k for k in free if starts[k] is not None and -6 <= starts[k] - x < 60]
        right = min((w[0] for w in got[r, c] if w[0] >= x - 1.5))
        near = near or [k for k in free if starts[k] is not None and abs(starts[k] - right) < 45]
        if near:
            k = min(near, key=lambda k: abs(starts[k] - right))
            for j in range(c, max(far, k + 1)):
                rows[r][j] = a if j == c else b if j == k else LEFT if j < far or j < k else rows[r][j]
        elif free and all(starts[k] is None for k in free):
            rows[r][c], rows[r][free[0]] = a, b
        else:  # a column that the table does not have yet
            wider.add(r)
            for i, row in enumerate(rows):
                y = row[c]
                if i == r:
                    new = [a, b]
                elif not real(y):
                    new = [y, y]
                elif (i, c) not in got:
                    new = [y, ""]
                else:
                    ws = got[i, c]
                    new = [y, ""] if all(w[2] <= x + 1.5 for w in ws) else ["", y] if all(w[0] >= x - 1.5 for w in ws) else [y, LEFT]
                rows[i] = row[:c] + new + row[c + 1:]
    return rows if did else None


_DOT = re.compile(r"[•·●▪◦\uf0b7]$")


def bullets(rows, box, words, page):
    rows, did = [list(r) for r in rows], []
    _, got, _, _, _ = place(rows, words, box, False)
    for (r, c), ws in got.items():
        if len(ws) < 8:
            continue
        ws = _with_marks(ws, words)
        dots = [w for w in ws if _DOT.match(w[4])]
        xs = sorted(w[0] for w in dots)
        jump = max(zip(xs, xs[1:]), key=lambda p: p[1] - p[0], default=None)
        if not jump or jump[1] - jump[0] < 60:
            continue
        second = [w for w in dots if w[0] >= jump[1] - 1]
        first = [w for w in dots if w[0] <= jump[0] + 1]
        if len(first) < 2 or len(second) < 2 or max(w[0] for w in second) - min(w[0] for w in second) > 3 or max(w[0] for w in first) - min(w[0] for w in first) > 3:
            continue
        x = min(w[0] for w in second) - 1
        top = min(w[1] for w in dots) - 1
        inside = first[0][2] + 2  # text of a list starts to the right of its bullet
        low = [w for w in ws if w[1] > max(d[1] for d in dots) and w[0] < inside and not _DOT.match(w[4])]
        cut = min((w[1] for w in low), default=1e9) - 1
        over = [w for w in ws if top < w[1] < cut and w[0] < x < w[2]]
        if over:
            continue
        order = [[w for w in ws if w[1] <= top], [w for w in ws if top < w[1] < cut and w[0] < x], [w for w in ws if top < w[1] < cut and w[0] >= x], [w for w in ws if w[1] >= cut]]
        if any(o and _wide(o, words) for o in order[1:]):  # columns inside or below the lists
            continue
        if not (order[0] and _wide(order[0], words)):
            rows[r][c] = " ".join(filter(None, (_cell(o) for o in order if o)))
            did.append((r, c))
            continue
        # "Medicare-covered   $0 copay" above the lists is a row of its own
        first = c
        while first and rows[r][first - 1] == "":
            first -= 1
        far = c + spans(rows, r, c)[0]
        starts = {k: st.median([min(w[0] for w in v) for (i, j), v in got.items() if j == k and i != r and spans(rows, i, j)[0] == 1 and len(v) < 60] or [1e9]) for k in range(first, far)}
        pieces = []
        for w in sorted(order[0]):
            if pieces and w[0] - max(x[2] for x in pieces[-1]) < 1.2 * (w[3] - w[1]):
                pieces[-1].append(w)
            else:
                pieces.append([w])
        at = [min(starts, key=lambda k: abs(starts[k] - p[0][0])) for p in pieces]
        if len(set(at)) != len(at) or any(abs(starts[k] - p[0][0]) > 12 for k, p in zip(at, pieces)):
            continue
        upper = [_cell(pieces[at.index(k)]) if k in at else "" if first <= k < far else x for k, x in enumerate(rows[r])]
        lower = [" ".join(filter(None, (_cell(o) for o in order[1:] if o))) if k == first else LEFT if first < k < far else UP if x and x != LEFT else x for k, x in enumerate(rows[r])]
        return [*rows[:r], upper, lower, *rows[r + 1:]], [(r + 1, first)]
    return (rows, did) if did else (None, [])


def shift(rows, box, words, page):
    """The only text of a row starts where an earlier, empty column starts: it stands there and runs over the columns after it."""
    rows, did = [list(r) for r in rows], 0
    _, got, _, _, _ = place(rows, words, box, False)
    lefts = lambda k, r: [min(w[0] for w in v) for (i, j), v in got.items() if j == k and i != r and len(v) < 60]  # noqa: E731
    for r, row in enumerate(rows):
        full = [c for c, x in enumerate(row) if real(x)]
        if len(full) != 1 or not full[0] or row[full[0] - 1] != "" or len(row[full[0]].split()) < 8:
            continue
        c = full[0]
        mine = [w for (i, _), v in got.items() if i == r for w in v]
        if not mine:
            continue
        b = hull(mine)
        line = [w for w in words if box[0] - 2 <= w[0] and w[2] <= box[2] + 4 and b[1] - 1 <= (w[1] + w[3]) / 2 <= b[3] + 1 and re.search(r"\w", w[4])]
        x = min(w[0] for w in line)
        k = next((k for k in range(1, c) if row[k] == "" and lefts(k, r) and abs(st.median(lefts(k, r)) - x) < 26), None)
        if k is not None and lefts(c, r) and st.median(lefts(c, r)) - x > 26:
            rows[r] = row[:k] + [row[c]] + [LEFT] * (c - k) + row[c + 1:]
            did += 1
    return rows if did else None


def two_lists(rows, box, words, page):
    """One list printed in two columns below "Medicare-covered   $0 copay", read as two cells: back into one, for bullets()."""
    rows, did = [list(r) for r in rows], 0
    for r, row in enumerate(rows):
        for c in range(len(row) - 1):
            if real(row[c]) and real(row[c + 1]) and len(re.findall(r"[•·●▪]", row[c])) >= 2 and len(re.findall(r"[•·●▪]", row[c + 1])) >= 2:
                rows[r][c], rows[r][c + 1] = row[c] + " " + row[c + 1], LEFT
                did += 1
    return rows if did else None


_YES = re.compile(r"\W*(yes|no|none|n/?a|not covered|not applicable)\W*", re.I)


def _lines(ws):
    out = []
    for w in sorted(_whole(ws), key=lambda w: w[1] + w[3]):
        y = (w[1] + w[3]) / 2
        if out and y - out[-1][0] < 0.45 * (w[3] - w[1]):
            out[-1][1].append(w)
        else:
            out.append([y, [w]])
    return [(y, sorted(l)) for y, l in out]


def yes_rows(rows, box, words, page):
    """A drawn row with "Yes" printed several times under each other: one row for each. The amount stands level with its "Yes";
    a line in bold or italics right above it ("Ground Ambulance") is its heading."""
    _, got, _, _, _ = place(rows, words, box, False)
    styled = [s_["bbox"] for b in page.get_text("dict")["blocks"] for l in b.get("lines", []) for s_ in l["spans"] if s_["flags"] & 18 or re.search(r"bold|ital|obli", s_["font"], re.I)]
    marked = lambda ws: all(any(b[0] - 1 <= (w[0] + w[2]) / 2 <= b[2] + 1 and b[1] - 1 <= (w[1] + w[3]) / 2 <= b[3] + 1 for b in styled) for w in ws)  # noqa: E731
    out, did = [], 0
    for r, row in enumerate(rows):
        cells = {c: _lines(_with_marks(got[r, c], words)) for c in range(len(row)) if (r, c) in got}
        lists = [c for c, l in cells.items() if len(l) >= 2 and all(_YES.fullmatch(" ".join(w[4] for w in ws)) for _, ws in l)]
        if len(lists) < 2 or len({len(cells[c]) for c in lists}) > 1 or any(spans(rows, r, c) != (1, 1) for c in lists) or any(abs(a[0] - b[0]) > 3 for c in lists for a, b in zip(cells[c], cells[lists[0]])):
            out.append(row)
            continue
        ys, c = [y for y, _ in cells[lists[0]]], lists[0] - 1
        text = cells.get(c)
        level = [next((i for i, (y, _) in enumerate(text or []) if abs(y - q) < 5), None) for q in ys]
        cuts = None
        if text and None in level and spans(rows, r, c) == (1, 1):  # not level: heading and amount take turns, one pair for each Yes
            starts = [i for i in range(len(text)) if not i or marked(text[i][1]) and not marked(text[i - 1][1])]
            if marked(text[-1][1]) and len(starts) > 1:
                starts = []
            top = [text[i][0] for i in starts] + [1e9]
            if len(starts) == len(ys) and all(top[i] - 6 <= y < top[i + 1] - 1 for i, y in enumerate(ys)):
                cuts, level = starts, starts
        if not text or None in level or spans(rows, r, c) != (1, 1) or c and any(spans(rows, r, k)[0] > 1 for k in range(c) if real(row[k])):
            out.append(row)
            continue
        if cuts is None:  # a row begins where a paragraph begins, never inside a sentence
            step = min([b[0] - a[0] for a, b in zip(text, text[1:])] or [0])
            begin = [i for i in range(len(text)) if not i or text[i][0] - text[i - 1][0] > 1.2 * step or marked(text[i][1]) != marked(text[i - 1][1])]
            level = [max(j for j in begin if j <= i) for i in level]
        for i in level if cuts is None else []:
            cuts = cuts or []
            while i and marked(text[i - 1][1]) and not marked(text[i][1]) or i and cuts and i - 1 > cuts[-1] and marked(text[i - 1][1]) and marked(text[i][1]) and i not in level:
                i -= 1
            cuts.append(i)
        cuts[0] = 0
        if any(b <= a for a, b in zip(cuts, cuts[1:])):
            out.append(row)
            continue
        labels, fits = {}, True  # a second name in bold further down in the first columns belongs to the row it stands level with
        for k in range(c):
            ls = cells.get(k) or []
            new_name = [i for i in range(1, len(ls)) if marked(ls[i][1]) and (not marked(ls[i - 1][1]) or ls[i][0] - ls[i - 1][0] > 1.7 * (ls[i][1][0][3] - ls[i][1][0][1]))]
            for i in new_name:
                n = next((n for n in range(1, len(ys)) if abs(ls[i][0] - ys[n]) < 8 or abs(ls[i][0] - text[cuts[n]][0]) < 8), None)
                fits = fits and n is not None and spans(rows, r, k) == (1, 1)
                labels[k, n] = i
            gap = 1.2 * min([b[0] - a[0] for a, b in zip(ls, ls[1:])] or [0])
            if any(not marked(ls[i][1]) and ls[i][0] - ls[i - 1][0] > gap and any(abs(ls[i][0] - y) < 4 for y in ys[1:]) for i in range(1, len(ls))):
                fits = False  # a name in plain print that may belong to a later row
        for a, b in zip(cuts, [*cuts[1:], len(text)]):  # amount, heading, amount in one row: one of the amounts has no "Yes" of its own
            if re.search("a+h+a", "".join("h" if marked(ws) else "a" for _, ws in text[a:b])):
                fits = False
        if not fits:
            out.append(row)
            continue
        for n, (a, b) in enumerate(zip(cuts, [*cuts[1:], len(text)])):
            new = list(row) if not n else [UP if x else "" for x in row]
            for k in {k for k, _ in labels}:
                at = sorted((m, i) for (q, m), i in labels.items() if q == k)
                i = 0 if not n else next((i for m, i in at if m == n), None)
                if i is not None:
                    end = min([j for _, j in at if j > i] or [len(cells[k])])
                    new[k] = " ".join(_cell(ws) for _, ws in cells[k][i:end])
            new[c] = " ".join(_cell(ws) for _, ws in text[a:b])
            for k in lists:
                new[k] = _cell(cells[k][n][1])
            out.append(new)
        did += 1
    return out if did else None


def only_highlight(t, words, page):
    """The check took the edge of a colored highlight behind some words for a line between rows."""
    why = [re.fullmatch(r"row (\d+), column (\d+): a drawn line splits this cell into two rows", w) for w in t["why"]]
    if t["from"] != "drawn" or not why or not all(why):
        return False
    _, got, _, _, _ = place(t["rows"], words, t["box"], False)
    fills, strokes = [], []
    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] == "re" and d["type"] == "f" and 6 < it[1].height < 60:
                fills.append(it[1])
            elif it[0] == "re":
                strokes += [(it[1].y0, it[1].x0, it[1].x1), (it[1].y1, it[1].x0, it[1].x1)]
            elif it[0] == "l" and abs(it[1].y - it[2].y) < 1:
                strokes.append((it[1].y, min(it[1].x, it[2].x), max(it[1].x, it[2].x)))
    for m in why:
        r, c = int(m[1]) - 1, int(m[2]) - 1
        b = hull(got[r, c])
        right = min([w[0] for (i, j), ws in got.items() if j >= c + spans(t["rows"], r, c)[0] for w in ws] or [t["box"][2] + 5])
        if any(b[1] + 3 < y < b[3] - 3 and x1 > b[0] + 5 and x0 < b[2] - 5 for y, x0, x1 in strokes):
            return False
        inner = [f for f in fills if f.x0 < b[2] and f.x1 > b[0] and (b[1] + 3 < f.y0 < b[3] - 3 or b[1] + 3 < f.y1 < b[3] - 3)]
        if not inner or any(f.x1 > right or f.x0 < t["box"][0] - 3 for f in inner):
            return False
    return True


def joined(rows, box, words):
    """A cell that still holds the answers of two rows: "Yes" with more lines under it, or "... None Yes No" in a merged cell."""
    _, got, _, _, _ = place(rows, words, box, False)
    for (r, c), ws in got.items():
        ls = [" ".join(w[4] for w in l) for _, l in _lines(ws)]
        if len(ls) > 1 and re.fullmatch(r"\W*(yes|no)\W*", ls[0], re.I) or re.search(r"\b(Yes|No)\W+(Yes|No)\b", str(rows[r][c])):
            return True
    return False


def aside(rows, box, words, only=()):
    """Long texts that run over several columns make the check lose the columns. Each is compared by itself with the words
    printed at its place, and then taken out of the table and of the words. (rows, words) or None if one doesn't fit."""
    rows = [list(r) for r in rows]
    x0, y0, x1, y1 = box
    flat = sorted((w for w in words if x0 - 4 <= (w[0] + w[2]) / 2 <= x1 + 4 and y0 - 4 <= (w[1] + w[3]) / 2 <= y1 + 4), key=lambda w: (w[1] + w[3]) / 2)
    for r, row in enumerate(rows):
        for c, x in enumerate(row):
            if not real(x) or len(x.split()) < 6 or (spans(rows, r, c)[0] < 2 and (r, c) not in only):
                continue
            want = Counter(toks(x))
            ys = sorted({round((w[1] + w[3]) / 2, 1) for w in flat})
            first = toks(x)[0]
            hit = None
            for edge in sorted({round(w[0], 1) for w in flat if first in toks(w[4])}) if c else [x0 - 9]:
                for slack in (1, 16):  # a list's own bullets may stand a little to the left of the first word
                    right = [w for w in flat if w[0] >= edge - slack]
                    for i, a in enumerate(ys):
                        for j in range(i, len(ys)):
                            ws = [w for w in right if a - 0.1 <= (w[1] + w[3]) / 2 <= ys[j] + 0.1]
                            have = Counter(t for w in ws for t in toks(w[4]))
                            if have == want:
                                hit = ws
                                break
                            if have - want:
                                break
                        if hit:
                            break
                    if hit:
                        break
                if hit:
                    break
            if not hit or _wide(hit, words):  # a wide gap inside a line: several cells read as one text
                return None
            gone = {id(w) for w in hit}
            words = [w for w in words if id(w) not in gone]
            flat = [w for w in flat if id(w) not in gone]
            for k in range(c, c + spans(rows, r, c)[0]):
                rows[r][k] = ""
    return rows, words


def others(t, words, page):
    """The table as the lines between its rows show it, only the rows inside this table's box."""
    from read_tables import ruled_tables
    out = []
    x0, y0, x1, y1 = t["box"]
    for u in ruled_tables(page, words):
        a = u["box"]
        if min(a[2], x1) - max(a[0], x0) < 0.7 * (x1 - x0) or min(a[3], y1) - max(a[1], y0) < 0.7 * (y1 - y0):
            continue
        _, got, _, _, _ = place(u["rows"], words, a, False)
        inside = []
        for r in range(len(u["rows"])):
            ws = [w for (i, _), v in got.items() if i == r for w in v]
            if ws and y0 - 3 <= st.median((w[1] + w[3]) / 2 for w in ws) <= y1 + 3:
                inside.append(r)
        if len(inside) >= 2 and inside == list(range(inside[0], inside[-1] + 1)):
            rows = [["" if c == UP and not i else c for c in u["rows"][r]] for i, r in enumerate(inside)]
            ws = [w for (i, _), v in got.items() if i in inside for w in v]
            b = hull(ws)
            out.append({**t, "rows": rows, "box": [round(min(b[0], x0), 1), round(b[1], 1), round(max(b[2], x1), 1), round(b[3], 1)], "from": "ruled"})
    return out


def repair(t, words, page, judge):
    """The table repaired, or the table as it was."""
    if t["verdict"] in ("correct", "list"):
        return t
    if only_highlight(t, words, page) and not joined(t["rows"], t["box"], words) and not any(_wide(ws, words) for ws in place(t["rows"], words, t["box"], False)[1].values()):
        return {**t, "verdict": "correct", "why": [], "from": "repair: the line was only a highlight", "how": "drawn; the line in the cell is the edge of a highlight"}
    first = None
    for u in [t, *(others(t, words, page) if t["from"] != "ruled" else [])]:
        new = _repair(u, words, page, judge)
        if new["verdict"] == "correct" and not joined(new["rows"], new["box"], words):
            return new
        new = u if new["verdict"] == "correct" else new
        first = first or new
    return first


def _repair(t, words, page, judge):
    """The table repaired, or the table as it was."""
    count = lambda rows: Counter(x for r in rows for c in r if real(c) for x in toks(c))  # noqa: E731
    rows, how = [list(r) for r in t["rows"]], []
    for step, name in ((shift, "text moved to the column where it starts"), (two_lists, "one list again"), (split, "split at a drawn line"), (yes_rows, "one row for each Yes")):
        new = step(rows, t["box"], words, page)
        if new:
            rows, how = new, how + [name]
    new = spread(rows, t["box"], words, page) if how else None
    if new:
        rows, how = new, how + ["wide space in a merged cell"]
    new, cells = bullets(rows, t["box"], words, page)
    if new:
        rows, how = new, how + ["two lists read one after the other"]
    if count(rows) != count(t["rows"]):
        return t
    apart = aside(rows, t["box"], words, cells)
    if apart and apart[0] != rows and any(sum(map(real, r)) >= 2 for r in apart[0]):
        slim, rest = apart
        j = judge(tidy(slim), t["box"], rest, page, False)
        _, got, _, _, _ = place(tidy(slim), rest, t["box"], False)
        inside = [w for w in rest if t["box"][0] - 2 <= (w[0] + w[2]) / 2 <= t["box"][2] + 2 and t["box"][1] - 2 <= (w[1] + w[3]) / 2 <= t["box"][3] + 2]
        if j["verdict"] == "correct" and j["placed"] >= 0.95 and not any(_wide(ws, rest) for ws in got.values()) and count(slim) == Counter(x for w in inside for x in toks(w[4])):
            how = how or ["long text checked by itself"]
            return {**t, **j, "rows": rows, "box": t["box"], "verdict": "correct", "why": [], "from": "repair: " + ", ".join(how), "how": f"{t['from']}, then {', '.join(how)}"}
    if not how:
        return t
    j = judge(rows, t["box"], words, page, False)
    _, got, _, _, _ = place(rows, words, t["box"], False)
    if any(_wide(ws, words) and k not in cells for k, ws in got.items()):  # two texts in one cell are left
        return {**t, "why": [*t["why"], "repair refused: " + next(f'{k} ' + _cell(_whole(ws))[:80] for k, ws in got.items() if _wide(ws) and k not in cells)]}
    left = [w for w in j["why"] if not any(w == f"row {r + 1}, column {c + 1} holds two columns" for r, c in cells)]
    if left or j["placed"] < 0.95:
        return t
    return {**t, **j, "verdict": "correct", "why": [], "from": "repair: " + ", ".join(how), "how": f"{t['from']}, then {', '.join(how)}"}
