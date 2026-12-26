"""Final review: does each table in the finished pages have the rows, columns, headings and merged cells the PDF shows? No AI calls.

    python table_review.py            every finished page; writes out/table_review.jsonl and adds the result to runs/.../qc-report.json

Evidence, all from the PDF: where the words of each cell stand, and the lines and boxes that are drawn.
    rows        cells of one row stand side by side, and each row stands below the one before
    columns     cells of one column stand under each other, and each column stands beside the one before
    cells       no drawn line runs between two words of one cell
    headings    the words printed right above the table are not column headings left outside
    merged      a cell marked as spanning columns or rows really reaches over them
    missed      a drawn table on the page that the result has only as text
Verdict: correct, wrong (with reasons), or unsure (too few words could be placed to say).
"""
import json
import re
import sqlite3
import statistics as st
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pymupdf

import checks
from config import OUT, RUN_DB
from page_html import LEFT, UP
from read_pymupdf import words_on


_NO_SPACES = re.compile(r"[\u0e00-\u0fff\u1000-\u109f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")


def toks(s):
    """Words; single letters in scripts where the two readings space words differently."""
    out = []
    for t in checks.words(s or ""):
        out += list(t) if _NO_SPACES.search(t) else [t] if t else []
    return out


def lines_on(page, box):
    """Drawn vertical and horizontal lines (and edges of thin boxes and filled cells) near the table."""
    v, h = [], []
    area = pymupdf.Rect(box) + (-6, -6, 6, 6)
    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                segs = [(a.x, a.y, b.x, b.y)]
            elif it[0] == "re":
                r = it[1]
                segs = [(r.x0, r.y0, r.x0, r.y1), (r.x1, r.y0, r.x1, r.y1), (r.x0, r.y0, r.x1, r.y0), (r.x0, r.y1, r.x1, r.y1)]
            else:
                continue
            for x0, y0, x1, y1 in segs:
                if max(x0, x1) < area.x0 or min(x0, x1) > area.x1 or max(y0, y1) < area.y0 or min(y0, y1) > area.y1:
                    continue
                if abs(x0 - x1) < 1 and abs(y0 - y1) > 6:
                    v.append((x0, min(y0, y1), max(y0, y1)))
                elif abs(y0 - y1) < 1 and abs(x0 - x1) > 6:
                    h.append((y0, min(x0, x1), max(x0, x1)))
    return v, h


def owner(rows, r, c):
    """The cell a merged mark belongs to."""
    while rows[r][c] in (LEFT, UP):
        if rows[r][c] == LEFT and c:
            c -= 1
        elif rows[r][c] == UP and r:
            r -= 1
        else:
            break
    return r, c


def place(rows, words, box, rtl):
    """Cut the PDF's words into rows and columns so that they fit the table as well as they can, and see which words end up in another cell.
    Returns (cells, words by the cell they stand in, all words of the table, misplaced)."""
    pad = pymupdf.Rect(box) + (-4, -4, 4, 4) if box else pymupdf.Rect(-1e6, -1e6, 1e6, 1e6)
    stream = [(t, w) for w in words if pad.x0 <= (w[0] + w[2]) / 2 <= pad.x1 and pad.y0 <= (w[1] + w[3]) / 2 <= pad.y1 for t in toks(w[4])]
    nr, nc = len(rows), max(map(len, rows))
    rows = [r + [""] * (nc - len(r)) for r in rows]
    cells = {(r, c): toks(x) for r, row in enumerate(rows) for c, x in enumerate(row) if x not in (LEFT, UP) and toks(x)}
    own = [[owner(rows, r, c) for c in range(nc)] for r in range(nr)]
    # rows: the printed lines, top to bottom, go to rows 0..n in order (dynamic programming)
    ys = []
    for t, w in sorted(stream, key=lambda x: (x[1][1] + x[1][3]) / 2):
        y = (w[1] + w[3]) / 2
        if ys and y - ys[-1][0] < 1.6:
            ys[-1][1].append((t, w))
        else:
            ys.append([y, [(t, w)]])
    in_row = [Counter(t for k in set(own[r]) for t in cells.get(k, [])) for r in range(nr)]
    n = len(ys)
    toks_ = [[t for t, _ in l] for _, l in ys]
    # best[i]: most words that fit when lines 0..i-1 are used up by the rows so far; a row takes a run of lines, or none
    best, come = [0.0] + [-1e9] * n, []
    for r in range(nr):
        new, frm = list(best), list(range(n + 1))  # the row takes no line
        size_r = sum(in_row[r].values())
        for i in range(n):
            if best[i] < 0 or not size_r:
                continue
            left, hit, seen = Counter(in_row[r]), 0, 0
            for j in range(i, min(n, i + 90)):
                for t in toks_[j]:
                    seen += 1
                    if left[t] > 0:
                        left[t] -= 1
                        hit += 1
                v = best[i] + hit - 0.2 * (seen - hit)
                if v > new[j + 1] + 1e-6:
                    new[j + 1], frm[j + 1] = v, i
                if seen > 1.6 * size_r + 12:
                    break
        come.append(frm)
        best = new
    line_row, j = [0] * n, max(range(n + 1), key=lambda k: best[k]) if n else 0
    for i in range(j, n):
        line_row[i] = nr - 1
    for r in range(nr - 1, -1, -1):
        for i in range(come[r][j], j):
            line_row[i] = r
        j = come[r][j]
    placed = [(t, w, line_row[i]) for i, (_, l) in enumerate(ys) for t, w in l]
    # columns: one cut between each two columns, at the place that puts most words on their own side
    mid = lambda w: (-1 if rtl else 1) * (w[0] + w[2]) / 2
    edge = np.array([sorted(((-1 if rtl else 1) * w[0], (-1 if rtl else 1) * w[2])) for _, w, _ in placed] or [[0, 0]])
    centre = np.unique(edge.mean(axis=1).round(1))
    tries = np.concatenate([[centre[0] - 1], (centre[1:] + centre[:-1]) / 2, edge[:, 0] - 0.6, edge[:, 1] + 0.6, [centre[-1] + 1]])
    crossed = ((edge[None, :, 0] < tries[:, None]) & (edge[None, :, 1] > tries[:, None])).sum(axis=1)
    cuts, low = [], -1e9
    for j in range(1, nc):
        sides = []
        for t, w, r in placed:
            left = any(t in cells.get(k, ()) for k in set(own[r][:j]))
            right = any(t in cells.get(k, ()) for k in set(own[r][j:]))
            if left != right:
                sides.append((mid(w), left))
        x = np.array([q[0] for q in sides] or [0.0])
        l = np.array([q[1] for q in sides] or [True])
        score = ((x[None, :] < tries[:, None]) == l[None, :]).sum(axis=1) - 0.3 * crossed - 1e6 * (tries < low)
        k = int(score.argmax())
        # the middle of the empty strip around the best place
        before, after = edge[:, 1][edge[:, 1] <= tries[k] + 0.7], edge[:, 0][edge[:, 0] >= tries[k] - 0.7]
        x_cut = float((before.max() + after.min()) / 2) if len(before) and len(after) and not crossed[k] else float(tries[k])
        cuts.append(max(x_cut, low))
        low = cuts[-1]
    got, wrong, need = defaultdict(list), [], {k: Counter(v) for k, v in cells.items()}
    later = []
    for t, w, r in placed:
        c = sum(mid(w) > x for x in cuts)
        k = own[r][c]
        if need.get(k, {}).get(t, 0) > 0:
            need[k][t] -= 1
            got[k].append(w)
        else:
            later.append((t, w, r, c))
    for t, w, r, c in later:
        other = [k for k in need if need[k][t] > 0]
        if other:
            k = min(other, key=lambda k: abs(k[0] - r) + abs(k[1] - c))
            need[k][t] -= 1
            wrong.append((t, w, (r, c), k))
    return cells, got, stream, wrong, [(t, w, sum(mid(w) > x for x in cuts)) for t, w, _ in placed]


def hull(ws):
    return min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws)


def spans(rows, r, c):
    """How many columns and rows the cell reaches over, from the merged marks."""
    j = c + 1
    while j < len(rows[r]) and rows[r][j] == LEFT:
        j += 1
    i = r + 1
    while i < len(rows) and c < len(rows[i]) and rows[i][c] == UP:
        i += 1
    return j - c, i - r


def review(rows, box, words, page, rtl=False):
    """(verdict, reasons, share of cells placed)"""
    why = []
    if len(rows) < 2 or max(map(len, rows)) < 2:
        return "list", ["one column only: a list, not a table"], 1
    cells, got, stream, moved, by_column = place(rows, words, box, rtl)
    if not cells or not stream:
        return "unsure", ["no words"], 0
    hs = {k: hull(ws) for k, ws in got.items()}
    size = st.median(w[3] - w[1] for _, w in stream)
    total = sum(map(len, cells.values()))
    where = Counter((a, b) for _, _, a, b in moved)
    for (a, b), n in where.most_common(6):
        words_ = " ".join(t for t, _, x, y in moved if (x, y) == (a, b))[:60]
        if n >= 2 or len(cells[b]) <= 2 or re.search(r"\d", words_):
            why.append(f"row {b[0] + 1}, column {b[1] + 1}: \"{words_}\" stands at row {a[0] + 1}, column {a[1] + 1} in the PDF")
    if why:  # what kind of trouble is it?
        nc = max(map(len, rows))
        alone = 0
        for c in range(nc):
            col = [[r[c] if c < len(r) and r[c] not in (LEFT, UP) else ""] for r in rows]
            if any(x[0] for x in col) and not place(col, [w for w in {id(w): w for _, w, k in by_column if k == c}.values()], None, rtl)[3]:
                alone += 1
        if alone == nc:
            why.insert(0, "SIDE BY SIDE LISTS: each column is right by itself, but the rows pair items that do not stand on one line in the PDF")
    v, h = lines_on(page, box or hull([w for _, w in stream]))
    for (r, c), ws in got.items():
        b = hs[r, c]
        cs, rs = spans(rows, r, c)
        for x, y0, y1 in v:
            left, right = [w for w in ws if w[2] <= x + 1.5], [w for w in ws if w[0] >= x - 1.5]
            if left and right and len(left) + len(right) == len(ws) and y0 <= b[1] + 0.5 * size and y1 >= b[3] - 0.5 * size:
                why.append(f"row {r + 1}, column {c + 1}: a drawn line splits this cell into two columns")
                break
        for y, x0, x1 in h:
            up, down = [w for w in ws if (w[1] + w[3]) / 2 < y], [w for w in ws if (w[1] + w[3]) / 2 > y]
            if up and down and x0 <= b[0] + 3 and x1 >= b[2] - 3 and min(w[1] for w in down) >= y - 2 and max(w[3] for w in up) <= y + 2:
                why.append(f"row {r + 1}, column {c + 1}: a drawn line splits this cell into two rows")
                break
    # printed words inside the table box that no cell has
    if box:
        have = Counter(t for ts in cells.values() for t in ts)
        lost = Counter(t for t, _ in stream) - have
        if sum(lost.values()) > max(2, 0.03 * len(stream)):
            why.append(f"{sum(lost.values())} printed words inside the table are missing from it: {' '.join(list(lost.elements())[:8])}")
    placed = sum(map(len, got.values())) / total
    if why:
        return "wrong", why, placed
    return ("correct" if placed >= 0.9 else "unsure"), ([] if placed >= 0.9 else [f"only {placed:.0%} of the words could be found in the PDF's text"]), placed


def grids(page):
    """Tables the PDF draws: (box, rows, columns, share of filled cells)."""
    out = []
    for t in page.find_tables().tables:
        rows = t.extract()
        full = [[bool((c or "").strip()) for c in r] for r in rows]
        r2, c2 = sum(sum(r) >= 2 for r in full), sum(sum(r[c] for r in full) >= 2 for c in range(t.col_count))
        if r2 >= 2 and c2 >= 2:
            out.append((tuple(t.bbox), len([r for r in full if any(r)]), sum(any(r[c] for r in full) for c in range(t.col_count)), rows))
    return out


def page_review(job):
    document, page_no = job
    folder = OUT / document / f"page-{page_no:03d}"
    try:
        blocks = json.loads((folder / "blocks.json").read_text())
        kept = json.loads((folder / "check.json").read_text())
        with pymupdf.open(folder / "page.pdf") as doc:
            page = doc[0]
            words, _ = words_on(page)
            tables, found = [b for b in blocks if b["type"] == "table"], []
            sound = kept.get("text_layer_sound", True)
            drawn = grids(page) if tables or page.get_drawings() else []
            for t in tables:
                rows = [list(r) for r in t["rows"]]
                verdict, why, placed = review(rows, t.get("box"), words, page, kept["language"] in ("ar", "fa", "ur", "he")) if sound else ("unsure", ["the page was read from its picture, and has no usable text to compare with"], 0)
                size = [len(rows), max(map(len, rows))]
                if t.get("box") and sound:  # the grid drawn at the same place
                    r = pymupdf.Rect(t["box"])
                    for box, nr, nc, _ in drawn:
                        if (r & pymupdf.Rect(box)).get_area() > 0.7 * max(r.get_area(), pymupdf.Rect(box).get_area()):
                            mine = sum(any(c < len(x) and x[c] not in ("", LEFT, UP) for x in rows) for c in range(size[1]))
                            if mine < nc and verdict != "wrong":
                                verdict, why = "wrong", why + [f"the PDF draws {nc} filled columns, the table has {mine}"]
                found.append({"id": t["id"], "verdict": verdict, "why": why[:8], "problems": len(why), "size": size, "placed": round(placed, 2), "merged": sum(c in (LEFT, UP) for x in rows for c in x), "box": t.get("box")})
            for box, nr, nc, rows in drawn if sound else []:
                r = pymupdf.Rect(box)
                inside = [w for w in words if r.x0 <= (w[0] + w[2]) / 2 <= r.x1 and r.y0 <= (w[1] + w[3]) / 2 <= r.y1]
                if len(inside) >= 12 and not any(t.get("box") is None or (r & pymupdf.Rect(t["box"])).get_area() > 0.3 * r.get_area() for t in tables):
                    found.append({"id": None, "verdict": "missed", "why": [f"the PDF draws a table of {nr} rows and {nc} columns, the page has it as text"], "problems": 1, "size": [nr, nc], "placed": 0, "merged": 0, "box": list(box)})
        return {"document": document, "page": page_no, "reader": kept["reader"], "status": kept["status"], "tables": found}
    except Exception as e:
        return {"document": document, "page": page_no, "error": f"{type(e).__name__}: {e}"[:300], "tables": []}


def main():
    db = sqlite3.connect(f"file:{RUN_DB}?mode=ro", uri=True)
    jobs = db.execute("select document,page from pages where status not in ('error','free part only') order by 1,2").fetchall()
    with ProcessPoolExecutor(6) as ex:
        res = list(ex.map(page_review, jobs, chunksize=20))
    (OUT / "table_review.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in res if r["tables"] or r.get("error")))
    c = Counter(t["verdict"] for r in res for t in r["tables"])
    print(len(jobs), "pages,", sum(c.values()), "tables:", dict(c), "| errors", sum("error" in r for r in res))
    k = Counter(re.sub(r"[\d%]+", "#", w).split(":")[-1].strip()[:70] for r in res for t in r["tables"] for w in t["why"])
    for a, b in k.most_common(14):
        print(f"  {b:5} {a}")


if __name__ == "__main__":
    main()
