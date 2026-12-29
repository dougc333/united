"""Tables of page designs that repeat, code only. Each rule knows one design, and says nothing about a page that doesn't fit it exactly.

    dental    one-page dental plan sheets: gray label boxes above, black heading band, gray section bands, one row for each amount
    women     state pages of the 2022 women and children report: two tables side by side, on page 1 a shared one below them
    examples  the page "About these Coverage Examples" of a summary of benefits (Peg, Joe and Mia), three columns, each read on its own
    bars      stacked bars from left to right with a color key and a number in each part: one row for each bar, one column for each color
    annual    state pages of the 2024 annual report: one table, categories in bold at the left (its two line charts are not read)

apply(tables, page_pdf, rel_path, page) is called by run_tables.one_page after the general reader; a rule's table replaces the
tables it covers. A rule checks itself: every printed word inside the table's box must stand in the table exactly once.
"""
import re
from collections import Counter

import pymupdf

import repair_tables
from page_html import LEFT, UP
from read_pymupdf import _cell, logical, words_on
from read_tables import judge

mid = lambda w: (w[1] + w[3]) / 2  # noqa: E731
_plain = lambda s: Counter(re.sub(r"\s+", "", s))  # noqa: E731


def _bands(page):
    """(x0, y0, x1, y1, shade 0 black .. 1 white) of filled boxes, and the heights of long thin lines."""
    boxes, lines = [], []
    for d in page.get_drawings():
        r = d["rect"]
        if d.get("fill") and r.height > 6 and r.width > 60:
            boxes.append((r.x0, r.y0, r.x1, r.y1, sum(d["fill"]) / len(d["fill"])))
        elif r.height < 2 and r.width > 300:
            lines.append((r.y0 + r.y1) / 2)
    return sorted(boxes, key=lambda b: b[1]), sorted(lines)


def _complete(rows, words):
    return _plain("".join(c for r in rows for c in r if c not in (LEFT, UP))) == _plain("".join(w[4] for w in words))


def _starts(words, gap=3.5):
    """Left edges of groups of words, line by line, clustered."""
    xs = []
    lines = {}
    for w in words:
        lines.setdefault(round(w[3]), []).append(w)
    for ws in lines.values():
        ws.sort()
        xs += [w[0] for i, w in enumerate(ws) if not i or w[0] - ws[i - 1][2] > gap]
    out = []
    for x in sorted(xs):
        if not out or x - out[-1] > 8:
            out.append(x)
    return out


def dental(page, words):
    if not any(w[4] == "GUIDELINES" for w in words):
        return None
    boxes, lines = _bands(page)
    black = [b for b in boxes if b[4] < 0.1 and b[2] - b[0] > 500]
    gray = [b for b in boxes if 0.6 < b[4] < 0.9]
    if len(black) != 2 or not lines:
        return None
    top, head = black
    labels = [b for b in gray if b[2] - b[0] < 400 and top[1] < b[1] < head[1]]
    sections = [b for b in gray if b[2] - b[0] > 500 and b[1] > head[1]]
    end = max(lines)
    if len(labels) < 3 or len(sections) < 3 or end < sections[-1][3]:
        return None
    inside = lambda a, b: [w for w in words if a <= mid(w) < b]  # noqa: E731

    # above: one row for each gray label box
    edge = labels[0][2]
    rows = [inside(b[1], b[3] + (1 if b is labels[-1] else 0)) for b in labels]
    cols = _starts([w for r in rows for w in r if w[0] >= edge - 2], 9)
    if not 1 <= len(cols) <= 6:
        return None
    n = len(cols)
    at = lambda w: max([k for k, x in enumerate(cols) if x <= w[0] + 2] or [0])  # noqa: E731
    upper, held = [], inside(top[1] - 4, labels[0][1])
    for y in sorted({round(mid(w)) for w in held}):
        ws = sorted(w for w in held if round(mid(w)) == y)
        cells = [""] * n
        groups = []
        for w in ws:
            groups[-1].append(w) if groups and w[0] - groups[-1][-1][2] < 6 else groups.append([w])
        for g in groups:
            c = (g[0][0] + g[-1][2]) / 2
            if len(groups) < n and n % len(groups) == 0:  # a heading over several columns
                k = n // len(groups)
                j = groups.index(g) * k
                cells[j:j + k] = [_cell(g)] + [LEFT] * (k - 1)
            else:
                j = min(range(n), key=lambda k: abs((cols[k] + (cols[k + 1] if k + 1 < n else page.rect.width - 17)) / 2 - c))
                if cells[j]:
                    return None
                cells[j] = _cell(g)
        upper.append(["", *cells])
    for ws in rows:
        value = [w for w in ws if w[0] >= edge - 2]
        cells = [_cell([w for w in value if at(w) == k]) for k in range(n)]
        run = sorted(value)
        if n > 1 and len({round(mid(w)) for w in run}) == 1 and all(b[0] - a[2] < 5 for a, b in zip(run, run[1:])):  # one text over all columns
            cells = [_cell(run)] + [""] * (n - 1)
        if cells[0] and n > 1 and not any(cells[1:]):
            cells[1:] = [LEFT] * (n - 1)
        upper.append([_cell([w for w in ws if w[0] < edge - 2]), *cells])
    first = [w for w in held] + [w for r in rows for w in r]

    # below: a row for each amount in the second column
    hw = inside(head[1] - 4, sections[0][1])
    gl = next(w[0] for w in hw if w[4] == "BENEFIT")
    pays = sorted(w for w in hw if w[4].startswith("PAYS"))
    body = inside(sections[0][1], end)
    if len(pays) != 2:
        return None
    cut = [min(w[0] for w in body if re.fullmatch(r"\d+%", w[4]) and w[0] > 150) - 6, (pays[0][2] + pays[1][0]) / 2 - 2, min(gl, min((w[0] for w in body if w[0] > pays[1][2] - 3), default=gl)) - 2]
    col = lambda w: sum(w[0] >= x for x in cut)  # noqa: E731
    hcol = lambda w: 0 if w[0] < pays[0][0] - 30 else 3 if w[0] >= gl - 2 else 1 if (w[0] + w[2]) / 2 < (pays[0][2] + pays[1][0]) / 2 else 2  # noqa: E731
    heights = sorted({round(mid(w), 1) for w in body if col(w) == 3})
    near = 8.5 if any(1 < z - y < 8.5 for y, z in zip(heights, heights[1:])) else 10.9
    lower, used = [[_cell([w for w in hw if hcol(w) == k]) for k in range(4)]], list(hw)
    for b, nxt in zip(sections, [*sections[1:], None]):
        title = inside(b[1], b[3])
        title = [w for w in title if w[0] < 200 and w[4] == w[4].upper()]
        lower.append([_cell(title), LEFT, LEFT, LEFT])
        used += title
        part = [w for w in body if (b[3] - 5 <= mid(w)) and mid(w) < (nxt[1] if nxt else end) and w not in title and w not in used]
        if nxt:
            part = [w for w in part if not (w[0] < 200 and mid(w) > nxt[1])]
        ys = sorted(mid(w) for w in part if col(w) == 1)
        if not ys or any(z - y < 6 for y, z in zip(ys, ys[1:])):
            return None
        put = [[[], [], [], []] for _ in ys]
        for w in part:
            c = col(w)
            if c < 3:
                put[max([i for i, a in enumerate(ys) if a - 5 <= mid(w)] or [0])][c].append(w)
        blocks = []  # the guideline text: lines set close together are one text, and it stands level with its row
        for w in sorted((w for w in part if col(w) == 3), key=mid):
            if blocks and mid(w) - mid(blocks[-1][-1]) < near:
                blocks[-1].append(w)
            else:
                blocks.append([w])
        for k in blocks:
            c = (mid(k[0]) + mid(k[-1])) / 2
            i = min(range(len(ys)), key=lambda i: abs(ys[i] - c))
            if put[i][3] or abs(ys[i] - c) > 9:
                return None
            put[i][3] = k
        for cells in put:
            if not cells[0] or len(cells[1]) != 1 or len(cells[2]) != 1:
                return None
            lower.append([_cell(c) for c in cells])
        used += part
    out = []
    for r, ws in ((upper, first), (lower, used)):
        box = [min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws)]
        out.append((r, ws, box))
    everything = inside(top[1] - 4, end)
    if len({w[:5] for w in everything} ^ {w[:5] for w in first + used}):
        return None
    return out


def _filled(page):
    """(box, color) of every filled rectangle; a drawing can hold many."""
    out = []
    for d in page.get_drawings():
        if not d.get("fill") or min(d["fill"]) > 0.97:
            continue
        color, boxes = tuple(round(c, 2) for c in d["fill"]), [pymupdf.Rect(i[1]) for i in d["items"] if i[0] == "re"]
        if not boxes and all(i[0] == "l" for i in d["items"]):  # rectangles drawn as lines: four or five corners each
            pts, part = [(i[1], i[2]) for i in d["items"]], []
            for a, b in pts:
                if part and abs(part[-1].x - a.x) + abs(part[-1].y - a.y) > 0.1:
                    boxes.append(part)
                    part = []
                part += [a, b] if not part else [b]
            boxes = [pymupdf.Rect(min(p.x for p in q), min(p.y for p in q), max(p.x for p in q), max(p.y for p in q)) for q in [*boxes, part] if len({(round(p.x, 1), round(p.y, 1)) for p in q}) == 4]
        out += [(b, color) for b in boxes]
    return out


def bars(page, words):
    """Numbers are given to the color they stand on, the color to its name in the key. The length of every part must fit its number."""
    filled = _filled(page)
    keys = [(b, c) for b, c in filled if 4 < b.width < 11 and 4 < b.height < 11]
    colors = [c for _, c in keys]
    if not 2 <= len(keys) <= 7 or len(set(colors)) != len(keys) or max(b.y0 for b, _ in keys) - min(b.y0 for b, _ in keys) > 6:
        return None
    keys.sort(key=lambda k: k[0].x0)
    parts = [(b, c) for b, c in filled if c in colors and 12 < b.height < 45 and b.width > 1 and (b, c) not in keys]
    levels = sorted({round(b.y0) for b, _ in parts})
    levels = [y for i, y in enumerate(levels) if not i or y - levels[i - 1] > 3]
    if len(levels) < 2 or not all(b.y1 < keys[0][0].y0 for b, _ in parts):
        return None
    key_words, names, used = [], [], []
    for i, (b, _) in enumerate(keys):
        nxt = keys[i + 1][0].x0 if i + 1 < len(keys) else page.rect.width
        ws = [w for w in words if b.x1 - 1 <= w[0] < nxt - 1 and b.y0 - 6 < mid(w) < b.y1 + 22 and w[3] - w[1] < 17]
        if not ws:
            return None
        names.append(_cell(ws))
        key_words += ws
    left, right = min(b.x0 for b, _ in parts), max(b.x1 for b, _ in parts)
    rows, scale = [], []
    for y in levels:
        row = sorted((p for p in parts if abs(p[0].y0 - y) <= 3), key=lambda p: p[0].x0)
        if [c for _, c in row] != [c for _, c in keys] or any(abs(a[0].x1 - b[0].x0) > 1.5 for a, b in zip(row, row[1:])):
            return None
        y0, y1 = row[0][0].y0, row[0][0].y1
        cells = []
        for b, _ in row:
            n = [w for w in words if b.x0 <= (w[0] + w[2]) / 2 <= b.x1 and y0 - 2 < mid(w) < y1 + 2]
            if len(n) != 1 or not re.fullmatch(r"\d{1,3}%?", n[0][4]):
                return None
            cells.append(n[0])
            scale.append((b.width, int(n[0][4].strip("%"))))
        label = [w for w in words if w[2] <= left + 2 and y0 - 14 < mid(w) < y1 + 14]
        net = [w for w in words if w[0] >= right - 1 and y0 - 6 < mid(w) < y1 + 6]
        if not label or len(net) > 1 or any(c.isdigit() for w in label for c in w[4]):
            return None
        rows.append((label, cells, net))
        used += [*label, *cells, *net]
    unit = sum(a for a, _ in scale) / sum(n for _, n in scale)
    if any(abs(a / unit - n) > 1.1 for a, n in scale) or any(abs(sum(int(w[4].strip("%")) for w in c) - 100) > 2 for _, c, _ in rows):
        return None
    head, last = [], any(n for _, _, n in rows)
    if last:
        x0, x1 = min(n[0][0] for _, _, n in rows if n) - 60, max(n[0][2] for _, _, n in rows if n) + 60
        for w in sorted((w for w in words if x0 < (w[0] + w[2]) / 2 < x1 and w[0] >= right - 25 and levels[0] - 60 < mid(w) < levels[0] - 2), key=mid, reverse=True):
            if head and mid(head[-1]) - mid(w) > 14:
                break
            head.append(w)
        start = min((w for w in head if w[4] == "NET"), key=lambda w: w[0], default=None)
        if not start:
            return None
        head = [w for w in head if w[0] >= start[0] - 30]
    table = [["", *names, *([_cell(head)] if last else [])]] + [[_cell(a), *(w[4] for w in c), *([n[0][4] if n else ""] if last else [])] for a, c, n in rows]
    ws = used + key_words + head
    return [(table, ws, _box(used + head))]


MONEY = re.compile(r"\$[\d,]+(?:\.\d\d)?|\d+%|N/A")


def examples(page, words):
    starts = sorted((w for w in words if w[4] == "This" and any(v[4] == "EXAMPLE" and abs(mid(v) - mid(w)) < 3 and 0 < v[0] - w[2] < 6 for v in words)), key=lambda w: w[0])
    names = ("Peg", "Joe", "Mia")
    if len(starts) != 3 or any(b[0] - a[0] < 150 for a, b in zip(starts, starts[1:])):
        return None
    edges = [starts[0][0] - 12, starts[1][0] - 12, starts[2][0] - 12, page.rect.width]
    caption = [w for w in words if w[4] in ("Peg", "Joe's", "Joe’s", "Mia's", "Mia’s") and mid(w) < starts[0][1] - 20]
    foot = [w for w in words if w[4] == "total" and mid(w) > starts[0][1] + 60]
    if len(caption) != 3 or len(foot) != 3:
        return None
    out = []
    for k, name in enumerate(names):
        a, b = edges[k], edges[k + 1]
        low = max(mid(w) for w in foot if a <= w[0] < b)
        ws = [w for w in words if a <= w[0] < b and min(mid(c) for c in caption) - 4 <= mid(w) <= low + 4]
        lines = [(_cell(l), l) for _, l in _levels(ws)]
        at = lambda rx, start=0: next((i for i in range(start, len(lines)) if re.search(rx, lines[i][0])), None)  # noqa: E731
        i = [at(r"overall deductible"), at(r"^This EXAMPLE event"), at(r"^Total Example Cost"), at(rf"^In this example, {name} would pay"), at(rf"^The total {name} would pay is")]
        if None in i or i != sorted(i) or i[4] != len(lines) - 1:
            return None

        def rows(part):
            got, held = [], ""
            for text, l in part:
                m = re.fullmatch(rf"(.*?)\s*({MONEY.pattern})", text)
                if m and m[1]:
                    got.append([(held + " " + m[1]).strip(), m[2]])
                    held = ""
                elif MONEY.search(text):
                    return None
                elif re.fullmatch(r"Cost Sharing|What isn[’']t covered", text) and not held:
                    got.append([text, LEFT])
                else:
                    held += " " + text
            return None if held else got

        title = " ".join(t for t, _ in lines[:i[0]]).replace("pre- natal", "pre-natal")
        m = re.fullmatch(r"([^()]+?) (\(.+\))", title)
        costs, total, pay = rows(lines[i[0]:i[1]]), rows(lines[i[2]:i[3]]), rows(lines[i[3] + 1:])
        services = []
        for t, _ in lines[i[1] + 1:i[2]]:
            if services and services[-1].count("(") > services[-1].count(")"):
                services[-1] += " " + t
            else:
                services.append(t)
        if not m or not costs or len(costs) != 4 or not total or len(total) != 1 or not pay or len(pay) != 7 or not services:
            return None
        n = [float(r[1].strip("$").replace(",", "")) for r in pay if r[1].startswith("$")]
        if len(n) != 5 or abs(sum(n[:4]) - n[4]) > 0.5 and abs(sum(n[:4]) - n[4]) > 0.02 * n[4] + 10:  # the forms round some amounts
            return None
        out.append(([[m[1], LEFT], [m[2], LEFT], *costs, [lines[i[1]][0], LEFT], *[[x, LEFT] for x in services], *total, [lines[i[3]][0], LEFT], *pay], ws, _box(ws)))
    return out


def split_examples(blocks):
    """Each person's column as heading, costs, list, total and the table of what is paid, one after the other."""
    out = []
    for b in blocks:
        if b.get("from") != "rule: examples":
            out.append(b)
            continue
        rows = b["rows"]
        say = lambda t, x, **k: out.append({"type": t, "text": x, "size": b["size"], "box": b["box"], "indent": None, **k})  # noqa: E731,B023
        table = lambda r: out.append({**b, "rows": r, "cells": 2 * len(r)})  # noqa: E731,B023
        i, j, k = (next(n for n, x in enumerate(rows) if x[0].startswith(t)) for t in ("This EXAMPLE event", "Total Example Cost", "In this example"))
        say("heading", rows[0][0], level=2)
        say("paragraph", rows[1][0])
        table([[re.sub("^[■▪•]\\s*", "", c) for c in r] for r in rows[2:i]])
        say("paragraph", rows[i][0])
        for x in rows[i + 1:j]:
            say("item", x[0], level=1, marker="•")
        table(rows[j:j + 1])
        say("paragraph", rows[k][0])
        table(rows[k + 1:])
    blocks[:] = [{**b, "id": f"b{n}"} for n, b in enumerate(out, 1)]
    return []


def _levels(words, gap=3.5):
    """Lines of words: [(height on the page, words from left to right)]."""
    out = []
    for w in sorted(words, key=mid):
        if out and mid(w) - out[-1][0] < gap:
            out[-1][1].append(w)
        else:
            out.append([mid(w), [w]])
    return [(y, sorted(ws)) for y, ws in out]


def _box(ws):
    return [min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws)]


RATING = lambda rank: "+" * (5 - (int(rank) - 1) // 10)  # noqa: E731  the legend printed on every second page


def women(page, words):
    heads = sorted(w for w in words if w[4] == "Measures")
    if len(heads) != 2 or abs(heads[0][1] - heads[1][1]) > 3:
        return None
    y0 = heads[0][1] - 9
    shared = next((w for w in words if w[4] == "PHYSICAL" and mid(w) > y0), None)
    notes = [mid(w) for w in words if w[4] == "*" and w[0] < heads[0][0] + 4 and mid(w) > y0 + 100]
    end = min(notes) - 4 if notes else page.rect.height - 40
    if not shared and not notes:
        return None
    if shared:
        foot = [mid(w) for w in words if w[4] == "WOMEN" and mid(w) > mid(shared)]
        end = min(foot) - 6 if foot else end
    middle = heads[1][0] - 6
    parts = [("Women", lambda w: w[0] < middle, y0, mid(shared) - 6 if shared else end), ("Children", lambda w: w[0] >= middle, y0, mid(shared) - 6 if shared else page.rect.height - 60)]
    if shared:
        parts.append(("both", lambda w: True, mid(shared) - 6, end))
    out, top = [], None
    for name, side, a, b in parts:
        ws = [w for w in words if side(w) and a <= mid(w) < b]
        if name != "both":
            hw = [w for w in ws if mid(w) < heads[0][3] + 1]
            ws = [w for w in ws if w not in hw]
            values = sorted(w for w in hw if w[4] == "Value")
            rank, rating = [w for w in hw if w[4] == "Rank"], [w for w in hw if w[4] == "Rating"]
            if len(values) != 2 or len(rank) != 1 or len(rating) != 1 or len(hw) != 8:
                return None
            centers = [(w[0] + w[2]) / 2 for w in (*rating, *rank, *values)]
            top = ["Measures", "Rating", "State Rank", "State Value", "U.S. Value"]
        edge = centers[0] - 16
        rows = [top]
        for y, line in _levels(ws):
            cells = [[], [], [], [], []]
            for w in line:
                c = (w[0] + w[2]) / 2
                cells[0 if c < edge else 1 + min(range(4), key=lambda k: abs(centers[k] - c))].append(w)
            if not cells[0]:
                return None
            row = [_cell(c) for c in cells]
            if any(row[1:]):
                ok = all(re.fullmatch(r"[-–$]?[\d,]*\.?\d+%?|—", v) for v in row[2:]) and (row[1] == RATING(row[2]) if row[2].isdigit() else not row[1])
                if not ok:
                    return None
            else:
                row[1:] = [LEFT] * 4
            rows.append(row)
        out.append((rows, ws if name == "both" else ws + hw, _box(ws if name == "both" else ws + hw)))
        if name == "both":
            out[-1] += (top,)  # the headings are printed once, above the table for children; repeated here
    if shared:  # page 1: four highlights beside each other, a line between them: one row for each
        title = next((w for w in words if w[4] == "Highlights:"), None)
        below = min((w[1] for w in words if w[4] == "Women" and w[3] - w[1] > 14), default=0)
        cuts = sorted({round(d["rect"].x0) for d in page.get_drawings() if d["rect"].width < 1.5 and d["rect"].height > 60 and title and title[1] < d["rect"].y0 < below})
        if not title or len(cuts) != 3:
            return None
        ws, rows = [w for w in words if title[3] < mid(w) < below - 2], [["Highlights:", LEFT, LEFT]]
        for a, b in zip([0, *cuts], [*cuts, 9999]):
            part = [w for w in ws if a <= w[0] < b]
            big = [w for w in part if w[3] - w[1] > 18]
            if len(big) != 1 or not re.fullmatch(r"[\d.,]+%", big[0][4]):
                return None
            rows.append([_cell([w for w in part if w[3] <= big[0][1] + 6]), big[0][4], _cell([w for w in part if w is not big[0] and w[3] > big[0][1] + 6])])
            if not rows[-1][0] or not rows[-1][2].startswith("from"):
                return None
        out.append((rows, [title, *ws], _box([title, *ws])))
    else:  # page 2: the small box that says which rating belongs to which rank
        ws = [w for w in words if w[0] > page.rect.width * 0.8 and 70 < mid(w) < y0 - 20]
        rows = [[_cell([w]) for w in line] for _, line in _levels(ws)]
        if rows != [["Rating", "Rank"], ["+++++", "1–10"], ["++++", "11–20"], ["+++", "21–30"], ["++", "31–40"], ["+", "41–50"]]:
            return None
        out.append((rows, ws, _box(ws)))
    return out


def annual(page, words):
    head = [w for w in words if w[4] == "Measures" and w[3] - w[1] > 14]
    last = [w for w in words if w[4] == "Overall" and w[0] < 300 and mid(w) > 400]
    if len(head) != 1 or len(last) != 1:
        return None
    x0, y1 = head[0][0] - 3, last[0][3] + 3
    ws = [w for w in words if w[0] >= x0 and head[0][1] - 4 <= mid(w) < y1 and w is not head[0]]
    first = min(w[1] for w in ws if w[4] == "Social")
    hw = [w for w in ws if mid(w) < first - 1]
    values = sorted(w for w in hw if w[4] == "Value")
    rank = [w for w in hw if w[4] == "Rank"]
    if len(values) != 2 or len(rank) != 1 or len(hw) != 6:
        return None
    centers = [(w[0] + w[2]) / 2 for w in (*rank, *values)]
    body = [w for w in ws if w not in hw]
    second = x0 + 54  # where the names of the measures begin
    number = lambda w: (w[0] + w[2]) / 2 > centers[0] - 12  # noqa: E731
    band = lambda w: w[3] - w[1] > 11  # noqa: E731
    lines = sorted((r.y0 + r.y1) / 2 for d in page.get_drawings() for r in [d["rect"]] if r.height < 1.5 and r.x0 < x0 + 8 and r.x1 > x0 + 40)
    bands = _levels([w for w in body if band(w)], 5)
    small = [w for w in body if not band(w)]
    rows = [["", "", "State Rank", "State Value", "U.S. Value"]]
    column = lambda w: min(range(3), key=lambda k: abs(centers[k] - (w[0] + w[2]) / 2))  # noqa: E731
    for i, (y, line) in enumerate(bands):
        v = [[w for w in line if number(w) and column(w) == k] for k in range(3)]
        rows.append([_cell([w for w in line if not number(w)]), LEFT, *map(_cell, v)])
        if not (rows[-1][2].isdigit() or rows[-1][2] == "—") or not rows[-1][3] or rows[-1][4]:
            return None
        nxt = bands[i + 1][0] if i + 1 < len(bands) else y1
        part = [w for w in small if y < mid(w) < nxt]
        cuts = [y, *[l for l in lines if y + 9 < l < nxt - 9], nxt]
        for a, b in zip(cuts, cuts[1:]):
            here = [w for w in part if a <= mid(w) < b]
            if not here:
                if i + 1 < len(bands):
                    return None
                continue
            got = []
            for _, l in _levels([w for w in here if w[0] >= second]):
                v = [_cell([w for w in l if number(w) and column(w) == k]) for k in range(3)]
                text = [w for w in l if not number(w)]
                if all(v):
                    got.append([text, v])
                elif any(v) or not got:
                    return None
                else:
                    got[-1][0] += text
            name = _cell([w for w in here if w[0] < second])
            if not got or not name or any(not t or not all(re.fullmatch(r"[-–$]*[\d,]*\.?\d+%?|—|–", x) for x in v) for t, v in got):
                return None
            for j, (t, v) in enumerate(got):
                rows.append([name if not j else UP, _cell(t), *v])
    names = [r[0] for r in rows[1:] if r[1] != LEFT and r[0] != UP]
    if len(names) != 17:  # the same 17 categories for every state
        return None
    return [(rows, ws, _box(ws))]


def arrows(page, blocks):
    """The 2022 report draws a triangle before each percentage: up or down, red or green. Written in words here."""
    four = next((b for b in blocks if b.get("from") == "rule: women" and b["rows"][0][0] == "Highlights:"), None)
    if not four:
        return [] if not any(b["type"] != "table" and re.fullmatch(r"\s*[\d.,]+%\s*", b.get("text") or "") for b in blocks) else ["the arrows are not read"]
    drawn = sorted((d for d in page.get_drawings() if d.get("fill") and 6 < d["rect"].width < 16 and 6 < d["rect"].height < 16 and four["box"][1] < d["rect"].y0 < four["box"][3] and len(d["items"]) in (2, 3) and all(i[0] == "l" for i in d["items"])), key=lambda d: d["rect"].x0)
    if len(drawn) != 4:
        return [f"{len(drawn)} of 4 arrows are read"]
    for row, d in zip(four["rows"][1:], drawn):
        r, pts, (red, green, _) = d["rect"], [q for i in d["items"] for q in i[1:]], d["fill"]
        tip = [q for q in pts if abs(q.x - (r.x0 + r.x1) / 2) < 1.5]
        if not tip or not (red > 0.8 > 0.4 > green or green > 0.6 > 0.2 > red):
            return ["an arrow has another shape or color"]
        up = tip[0].y < (r.y0 + r.y1) / 2
        row[1] = f"{'▲ increased' if up else '▼ decreased'} {row[1]} ({'red: worse' if red > green else 'green: better'})"  # the wording dc asked for on page 59
    return []


RULES = {"dental": (re.compile(r"/1?P\d+[^/]*\.pdf$"), dental), "women": (re.compile(r"allstatesums-hwc2022\.pdf$"), women), "annual": (re.compile(r"allstatesummaries-ahr24\.pdf$"), annual), "bars": (re.compile(r"retirement-in-the-usa|survey|report", re.I), bars), "examples": (re.compile(r"SBC|-EPO-|sbc"), examples)}


def after(page, blocks, rel_path):
    """What the drawings of these designs say beside the words. Reasons why the page still needs a model."""
    if RULES["women"][0].search(rel_path):
        # "Alabama" stands under the logo on every second page, for every state, and can't be seen: left over from the first one
        blocks[:] = [b for b in blocks if not (b["type"] != "table" and b.get("text", "").strip() == "Alabama" and b["box"][0] > 500 and b["box"][3] < 40)]
        return arrows(page, blocks)
    if any(b.get("from") == "rule: examples" for b in blocks):
        return split_examples(blocks)
    if RULES["annual"][0].search(rel_path):
        return ["two line charts are not read"]
    return []


def apply(tables, page_pdf, rel_path, page_no):
    for name, (rx, rule) in RULES.items():
        if not rx.search(rel_path):
            continue
        with pymupdf.open(page_pdf) as doc:
            got = rule(doc[0], logical(words_on(doc[0])[0]))
        if not got or not all(_complete(r[1:] if again else r, ws) for r, ws, _, *again in got):
            continue
        got = [g[:3] for g in got]
        boxes = [pymupdf.Rect(b) for _, _, b in got]
        new = [{"type": "table", "text": "", "size": 10, "rows": r, "box": [round(x, 1) for x in b], "verdict": "correct", "why": [], "placed": 1.0, "cells": sum(map(len, r)),
                "from": f"rule: {name}", "how": "a rule for this design; every printed word is in the table once", "indent": None} for r, _, b in got]
        rest = [t for t in tables if not any(abs(pymupdf.Rect(t["box"]) & b) > 0.2 * min(abs(pymupdf.Rect(t["box"])), abs(b)) for b in boxes)]
        return sorted(rest + new, key=lambda t: t["box"][1])
    if any(t["verdict"] not in ("correct", "list") for t in tables):
        with pymupdf.open(page_pdf) as doc:
            words = logical(words_on(doc[0])[0])
            tables = [repair_tables.repair(t, words, doc[0], judge) for t in tables]
    return tables
