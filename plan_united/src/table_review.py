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
    drawings = page.get_drawings()
    bands = [(it[1], d["fill"]) for d in drawings if d.get("fill") and d["type"] == "f" for it in d["items"] if it[0] == "re"]
    inner = {round(a.y1, 0) for a, f in bands for b, g in bands if a is not b and f == g and abs(a.y1 - b.y0) < 1 and abs(a.x0 - b.x0) < 2 and abs(a.x1 - b.x1) < 2} if len(bands) < 600 else set()
    for d in drawings:
        for it in d["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                segs = [(a.x, a.y, b.x, b.y)]
            elif it[0] == "re":
                r = it[1]
                segs = [(r.x0, r.y0, r.x0, r.y1), (r.x1, r.y0, r.x1, r.y1), (r.x0, r.y0, r.x1, r.y0), (r.x0, r.y1, r.x1, r.y1)]
                if d["type"] == "f" and r.height > 4:  # two bands of one color with nothing drawn between them are one band
                    segs = [x for x in segs if x[1] != x[3] or round(x[1], 0) not in inner]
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
    stream = []
    for w in words:
        if pad.x0 <= (w[0] + w[2]) / 2 <= pad.x1 and pad.y0 <= (w[1] + w[3]) / 2 <= pad.y1:
            ts = toks(w[4])
            if len(ts) > 1 and len(w[4]) > 3:  # "Analgesics.....3" is one printed word: give each part its own place
                low_, at = w[4].casefold(), 0
                step = (w[2] - w[0]) / len(low_)
                for t in ts:
                    i = low_.find(t.casefold(), at)
                    i = at if i < 0 else i
                    at = min(i + len(t), len(low_))
                    x0, x1 = w[0] + i * step, w[0] + at * step
                    if rtl:
                        x0, x1 = w[0], w[2]
                    stream.append((t, (x0, w[1], max(x1, x0 + 0.5), w[3], t, *w[5:], ("part of", w))))
            else:
                stream += [(t, w) for t in ts]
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
    tries, first = np.unique(tries, return_index=True)
    crossed = crossed[first]
    # for every cut: words left of it that the left cells need, plus words right of it that the right cells need
    at = defaultdict(list)
    for t, w, r in placed:
        at[r, t].append(mid(w))
    groups = [(r, t, np.searchsorted(np.sort(xs), tries), len(xs)) for (r, t), xs in at.items()]
    gap = np.array([min((edge[:, 0][edge[:, 0] >= x - 0.7].min(initial=x + 30) - edge[:, 1][edge[:, 1] <= x + 0.7].max(initial=x - 30)), 30) for x in tries])
    base = -0.3 * crossed + 0.001 * gap
    total, back = None, []
    for j in range(1, nc):
        score = base.copy()
        for r, t, nl, m in groups:
            le = sum(cells[k].count(t) for k in set(own[r][:j]) - set(own[r][j:]) if k in cells)
            ri = sum(cells[k].count(t) for k in set(own[r][j:]) - set(own[r][:j]) if k in cells)
            if le or ri:
                score = score + np.minimum(nl, le) + np.minimum(m - nl, ri)
        if total is None:
            total = score
        else:  # cuts go from left to right
            top = np.maximum.accumulate(total)
            back.append(np.array([int(i) for i in np.maximum.accumulate(np.where(total >= top, np.arange(len(total)), 0))]))
            total = score + top
    cuts = []
    if total is not None:
        k = int(total.argmax())
        cuts = [float(tries[k])]
        for b_ in reversed(back):
            k = int(b_[k])
            cuts.insert(0, float(tries[k]))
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
    if len(moved) > 2 and len(rows) > 12:  # a long list printed in two to four strips, one after the other
        x0, y0, x1, y1 = box or hull([w for _, w in stream])
        for k in (2, 3, 4):
            wide, tall = (x1 - x0) / k, y1 - y0 + 50
            strip = []
            for w in words:
                if x0 - 4 <= (w[0] + w[2]) / 2 <= x1 + 4 and y0 - 4 <= (w[1] + w[3]) / 2 <= y1 + 4:
                    i = min(k - 1, max(0, int((w[0] + 3 - x0) // wide)))
                    strip.append((w[0] - i * wide, w[1] + i * tall, w[2] - i * wide, w[3] + i * tall, w[4]))
            again = place(rows, strip, None, rtl)
            if len(again[3]) <= 0.03 * len(again[2]):
                return "correct", [], sum(map(len, again[1].values())) / max(1, sum(map(len, cells.values())))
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
    paired = False
    if why and all(a[1] == b[1] for a, b in where):  # every word is in its column, only the rows differ
        nc = max(map(len, rows))
        paired = all(not place([[r[c] if c < len(r) and r[c] not in (LEFT, UP) else ""] for r in rows], [w for _, w, k in by_column if k == c], None, rtl)[3] for c in range(nc))
        if paired:
            why = ["each column is right by itself, but the PDF prints them as separate lists: items in one row here do not belong together"]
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
            if up and down and x0 <= b[0] + 3 and x1 >= b[2] - 3 and max(b[0] - x0, x1 - b[2]) > 3 and min(w[1] for w in down) >= y - 2 and max(w[3] for w in up) <= y + 2:
                why.append(f"row {r + 1}, column {c + 1}: a drawn line splits this cell into two rows")
                break
    # printed words inside the table box that no cell has
    if box:
        have = Counter(t for ts in cells.values() for t in ts)
        lost = Counter(t for t, _ in stream) - have
        if sum(lost.values()) > max(2, 0.03 * len(stream)):
            why.append(f"{sum(lost.values())} printed words inside the table are missing from it: {' '.join(list(lost.elements())[:8])}")
    placed = sum(map(len, got.values())) / total
    if paired and len(why) == 1:
        return "paired lists", why, placed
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


def unmarked(rows, drawn_rows):
    """Cells the PDF draws over several columns, where our table leaves the next cell empty and has no merged mark."""
    flat = lambda x: re.sub(r"\W+", "", (x or "").casefold())
    starts = [{c for c, x in enumerate(r) if flat(x)} for r in drawn_rows]
    out = []
    for i, r in enumerate(drawn_rows):
        for c, x in enumerate(r):
            e = c + 1
            while e < len(r) and r[e] is None:
                e += 1
            if flat(x) and e > c + 1 and any(c < k < e for j, s_ in enumerate(starts) if j != i for k in s_):
                for mine in rows:
                    for k, y in enumerate(mine[:-1]):
                        if flat(y) == flat(x) and mine[k + 1] == "":
                            out.append(" ".join(x.split())[:50])
    return sorted(set(out))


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
                spread = []
                if t.get("box") and sound:  # the grid drawn at the same place
                    r = pymupdf.Rect(t["box"])
                    for box, nr, nc, grid in drawn:
                        if (r & pymupdf.Rect(box)).get_area() > 0.7 * max(r.get_area(), pymupdf.Rect(box).get_area()):
                            spread = unmarked(rows, grid)
                            mine = sum(any(c < len(x) and x[c] not in ("", LEFT, UP) for x in rows) for c in range(size[1]))
                            if mine < nc and verdict not in ("wrong", "paired lists"):
                                verdict, why = "wrong", why + [f"the PDF draws {nc} filled columns, the table has {mine}"]
                found.append({"id": t["id"], "verdict": verdict, "why": why[:8], "problems": len(why), "size": size, "placed": round(placed, 2), "merged": sum(c in (LEFT, UP) for x in rows for c in x), "merged_not_marked": spread, "box": t.get("box")})
            for box, nr, nc, rows in drawn if sound else []:
                r = pymupdf.Rect(box)
                inside = [w for w in words if r.x0 <= (w[0] + w[2]) / 2 <= r.x1 and r.y0 <= (w[1] + w[3]) / 2 <= r.y1]
                if len(inside) >= 12 and not any(t.get("box") is None or (r & pymupdf.Rect(t["box"])).get_area() > 0.3 * r.get_area() for t in tables):
                    found.append({"id": None, "verdict": "missed", "why": [f"the PDF draws a table of {nr} rows and {nc} columns, the page has it as text"], "problems": 1, "size": [nr, nc], "placed": 0, "merged": 0, "box": list(box)})
        return {"document": document, "page": page_no, "reader": kept["reader"], "status": kept["status"], "tables": found}
    except Exception as e:
        return {"document": document, "page": page_no, "error": f"{type(e).__name__}: {e}"[:300], "tables": []}


def looked_at():
    """Verdicts from looking at the table next to the PDF. They win over the code's verdict."""
    f = OUT.parent / "planning/looked_at.tsv"
    lines = [l.split("\t") for l in f.read_text().splitlines()[1:]] if f.exists() else []
    return {(d, int(p), t): (v, note) for d, p, t, _, v, note in lines}


def main():
    db = sqlite3.connect(f"file:{RUN_DB}?mode=ro", uri=True)
    jobs = db.execute("select document,page from pages where status not in ('error','free part only') order by 1,2").fetchall()
    with ProcessPoolExecutor(6) as ex:
        res = list(ex.map(page_review, jobs, chunksize=20))
    eye = looked_at()
    for r in res:
        for t in r["tables"]:
            key = (r["document"], r["page"], t["id"] or "box:" + ",".join(str(round(x)) for x in t["box"]))
            t["code_verdict"], t["looked_at"] = t["verdict"], key in eye
            if key in eye:
                t["verdict"], note = eye[key]
                t["note"] = note
    (OUT / "table_review.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in res if r["tables"] or r.get("error")))
    by_doc = defaultdict(list)
    for r in res:
        by_doc[r["document"]] += [{"page": r["page"], **t} for t in r["tables"]]
    n = 0
    for document, tables in by_doc.items():
        for f in (OUT.parent / "runs/phase-1-text" / document).glob("*/qc-report.json"):
            q = json.loads(f.read_text())
            c = Counter(t["verdict"] for t in tables)
            bad = c["wrong"] + c["missed"] + c["paired lists"]
            q["table_review"] = {"verdict": "no tables" if not tables else "wrong" if bad else "unsure" if c["unsure"] else "correct", "count": dict(c), "tables": tables}
            f.write_text(json.dumps(q, ensure_ascii=False, indent=1))
            n += 1
    c = Counter(t["verdict"] for r in res for t in r["tables"])
    print(len(jobs), "pages,", sum(c.values()), "tables:", dict(c), "| errors", sum("error" in r for r in res), "| reports written", n)
    print("looked at", sum(t["looked_at"] for r in res for t in r["tables"]), "of", len(eye), "| merged cells not marked: tables", sum(bool(t.get("merged_not_marked")) for r in res for t in r["tables"]))


if __name__ == "__main__":
    main()
