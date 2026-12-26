"""Checkboxes that are only a drawing or a form field in the PDF: writes them before their words, ☑ if ticked and ☐ if not. No AI.

    python drawn_boxes.py scan            all finished pages -> planning/drawn_boxes.json (the boxes of each page, and whether every one found its words)
    python drawn_boxes.py write           puts them into blocks.json and page.html; the old files go to runs/pages_before_boxes/<same path>

A box is an empty square of 5 to 16 points with a drawn outline and words close to its right. A filled square is a chart key and stays out, and so
do squares that touch each other (cells of a grid). A page is only changed if every box found its place and the page can be written again word for word.
"""
import csv
import html
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import pymupdf

from config import HOME, PDFS
from page_html import BOXES, page_html

SIGN = re.compile("[" + "".join(BOXES) + "]")
OUT = HOME / "planning/drawn_boxes.json"


def shade(c):
    """The grey edges a PDF program draws inside an empty form field are not a tick."""
    return max(c) - min(c) < 0.06 and min(c) >= 0.4


def squares(page):
    """Empty squares, and small dark shapes that may be a tick."""
    found, marks = [], []
    for g in page.get_drawings():
        fill, line = g["fill"], g["color"]
        light = fill is None or min(fill) > 0.93
        if light and line is not None and min(line) < 0.8:
            shapes = [pymupdf.Rect(i[1]) if i[0] == "re" else i[1].rect for i in g["items"] if i[0] in ("re", "qu")]
            if not shapes and 3 <= len(g["items"]) <= 5 and all(i[0] == "l" for i in g["items"]):
                shapes = [g["rect"]]
            found += [r for r in shapes if 5 <= r.width <= 16 and 5 <= r.height <= 16 and abs(r.width - r.height) < 2]
        r = g["rect"]
        if (fill is not None and max(fill) < 0.85 and not shade(fill) or fill is None and line is not None and not shade(line)) and 3 <= r.width <= 20 and 3 <= r.height <= 20 and any(i[0] in "lc" for i in g["items"]):
            marks.append(r)
    return found, marks


def boxes(page):
    found, marks = squares(page)
    out = []
    for r in found:
        if any((r & o[0]).get_area() > 0.3 * min(r.get_area(), o[0].get_area()) for o in out):
            continue
        if sum(1 for q in found if abs(q.x0 - r.x1) < 1.2 and abs(q.y0 - r.y0) < 2 or abs(q.x1 - r.x0) < 1.2 and abs(q.y0 - r.y0) < 2):
            continue  # cells of a grid
        inside = [m for m in marks if (m & r).get_area() > 0.3 * m.get_area() and not (abs(m.width - r.width) < 1.5 and abs(m.height - r.height) < 1.5 and abs(m.x0 - r.x0) < 1.5)]
        out.append((r, bool(inside)))
    for w in page.widgets():
        if w.field_type in (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON):
            on = w.field_value not in (None, "", "Off", False)
            k = next((k for k, o in enumerate(out) if (o[0] & w.rect).get_area() > 0.3 * min(o[0].get_area(), w.rect.get_area())), None)
            if k is None:
                out.append((w.rect, on))
            elif on:
                out[k] = (out[k][0], True)
    return out


def words_after(r, words, others):
    """The words on the box's line up to the next box, at most five."""
    mid = (r.y0 + r.y1) / 2
    height = lambda w: (w[1] + w[3]) / 2  # noqa: E731
    near = [w for w in words if -2 <= w[0] - r.x1 <= 14 and abs(height(w) - mid) < 15] or [w for w in words if -2 <= w[0] - r.x1 <= 14 and 0 < height(w) - mid < 22]
    if not near:
        return []
    first = min(near, key=lambda w: (abs(height(w) - mid) // 4, w[0]))
    line = sorted((w for w in words if w[0] >= first[0] and abs(height(w) - height(first)) < 3), key=lambda w: w[0])
    stop = min((o.x0 for o in others if o.x0 > r.x1 and o.y0 < mid < o.y1), default=1e9)
    out = [line[0]]
    for w in line[1:]:
        if len(out) == 5 or w[0] >= stop - 1 or w[0] - out[-1][2] > 12:
            break
        out.append(w)
    text = " ".join(w[4] for w in out)
    for a, b in (("ﬁ", "fi"), ("ﬂ", "fl"), ("ﬀ", "ff"), ("ﬃ", "ffi"), ("ﬄ", "ffl")):
        text = text.replace(a, b)
    return [text.split()[:5], [(first[0] + first[2]) / 2, height(first)]] if text.split() else []


def places(blocks):
    """Every text of the page that can hold a box: (block, row, column) and the text."""
    for k, b in enumerate(blocks):
        if b["type"] == "table":
            for i, r in enumerate(b["rows"]):
                for j, c in enumerate(r):
                    if c and c not in ("<<", "^^"):
                        yield (k, i, j), c
        elif b.get("text"):
            yield (k,), b["text"]


def put(blocks, found):
    """Blocks with the signs, or None and the reason."""
    texts, at = dict(places(blocks)), []
    groups = defaultdict(list)
    for r, on, (ws, (x, y)) in found:
        inside = [k for k, b in enumerate(blocks) if b.get("box") and b["box"][0] - 2 <= x <= b["box"][2] + 2 and b["box"][1] - 2 <= y <= b["box"][3] + 2]
        inside = min(inside, key=lambda k: pymupdf.Rect(blocks[k]["box"]).get_area(), default=None)
        groups[tuple(ws), inside].append((r, on))
    for (ws, block), rs in sorted(groups.items(), key=lambda x: -len(x[0][0])):  # long phrases first, a short one takes what is left
        spots = []
        for n in range(len(ws), 0, -1):
            rx = re.compile(r"(?<!\S)" + r"\s+".join(map(re.escape, ws[:n])) + ("" if n < len(ws) else r"(?!\w)"))
            spots = [(p, m.start()) for p, t in texts.items() if block in (None, p[0]) for m in rx.finditer(t) if (p, m.start()) not in {a[:2] for a in at}]
            if len(spots) >= len(rs):
                break
        if len(spots) != len(rs):
            starts = [s for s in spots if s[1] == 0 or texts[s[0]][s[1] - 1] == "\n"]
            if len(starts) != len(rs):
                return None, f"{' '.join(ws)!r}: {len(rs)} boxes, {len(spots)} places"
            spots = starts
        if len({on for _, on in rs}) > 1:  # same words, one ticked and one not: the order decides, from top to bottom in each column
            rs = sorted(rs, key=lambda x: (x[0].x0 // 150, x[0].y0))
        at += [(p, s, "☑" if on else "☐") for (p, s), (_, on) in zip(spots, rs)]
    if len({(p, s) for p, s, _ in at}) != len(at):
        return None, "two boxes at one place"
    new = json.loads(json.dumps(blocks))
    for p, s, sign in sorted(at, key=lambda x: (x[0], -x[1])):
        b = new[p[0]]
        if len(p) == 3:
            c = b["rows"][p[1]][p[2]]
            b["rows"][p[1]][p[2]] = c[:s] + sign + " " + c[s:]
        elif b["type"] == "item" and s == 0 and not re.search(r"\w", (b.get("marker") or "").replace("o", "")):
            b["marker"] = sign
        else:
            b["text"] = b["text"][:s] + sign + " " + b["text"][s:]
    for b in new:  # the same box stored as the letter o of a symbol font
        if b["type"] == "table":
            b["rows"] = [[re.sub(r"(?<!\S)o (?=[☐☑])", "", c or "") for c in r] for r in b["rows"]]
        elif b.get("text"):
            b["text"] = re.sub(r"(?<!\S)o (?=[☐☑])", "", b["text"])
    return new, ""


def signs(blocks):
    return len(SIGN.findall(" ".join((b.get("marker") or "") + (b.get("text") or "") + str(b.get("rows") or "") for b in blocks)))


def scan(job):
    rel, pages = job
    out = []
    with pymupdf.open(PDFS.parent / rel) as doc:
        for p, folder in pages:
            page = doc[p - 1]
            found = boxes(page)
            if not found:
                continue
            words = page.get_text("words")
            rows = [(r, on, words_after(r, words, [o[0] for o in found])) for r, on in found]
            if not any(x[2] for x in rows):
                continue
            blocks = json.loads((HOME / folder / "blocks.json").read_text())
            for n, (r, on, ws) in enumerate(rows):  # words the PDF's word list doesn't have, but the page does
                near = [b for b in blocks if not ws and b["type"] != "table" and b.get("text") and b.get("box") and -2 <= b["box"][0] - r.x1 <= 14 and b["box"][1] - 14 < (r.y0 + r.y1) / 2 < b["box"][3] + 4]
                if len(near) == 1:
                    rows[n] = (r, on, [near[0]["text"].split()[:5], [near[0]["box"][0] + 3, (near[0]["box"][1] + near[0]["box"][3]) / 2]])
            named = [x for x in rows if x[2]]
            have = signs(blocks)
            new, why = (None, f"has {have} signs already") if have else put(blocks, named) if len(named) == len(rows) else (None, "a box without words")
            out.append({"rel_path": rel, "page": p, "folder": folder, "boxes": len(named), "ticked": sum(x[1] for x in named), "no_words": len(rows) - len(named), "why_not": why, "words": [("☑ " if x[1] else "☐ ") + " ".join(x[2][0]) for x in named], "blocks": new})
    return out


def main():
    if sys.argv[1] == "scan":
        jobs, seen = defaultdict(list), set()
        for r in csv.DictReader(open(HOME / "planning/batch2_final.csv", encoding="utf-8-sig")):
            if r["state"].startswith("finished") and not r["read_by"].startswith("copy") and r["folder"] not in seen:
                seen.add(r["folder"])
                jobs[r["rel_path"]].append((int(r["page"]), r["folder"]))
        with ProcessPoolExecutor(4) as x:
            OUT.write_text(json.dumps([o for part in x.map(scan, jobs.items()) for o in part], ensure_ascii=False))
    n = Counter()
    for r in json.loads(OUT.read_text()):
        if r["why_not"]:
            n["left alone: " + ("has signs already" if "already" in r["why_not"] else "a box found no single place")] += 1
            continue
        f = HOME / r["folder"]
        old, blocks = (f / "page.html").read_text(encoding="utf-8"), json.loads((f / "blocks.json").read_text())
        title, lang = html.unescape(re.search(r"<title>(.*) page \d+</title>", old)[1]), re.search(r'<html lang=["\']([^"\']*)', old)[1]
        if signs(blocks) or page_html(blocks, title, r["page"], lang) != old:
            n["left alone: already done" if signs(blocks) else "left alone: page can't be written again word for word"] += 1
            r["why_not"] = "not the same when written again"
            continue
        n["pages"] += 1
        n["boxes"] += r["boxes"]
        n["ticked"] += r["ticked"]
        if sys.argv[1] == "write":
            keep = HOME / "runs/pages_before_boxes" / r["folder"]
            keep.mkdir(parents=True, exist_ok=True)
            for name in ("page.html", "blocks.json"):
                if not (keep / name).exists():
                    (keep / name).write_bytes((f / name).read_bytes())
            (f / "blocks.json").write_text(json.dumps(r["blocks"], ensure_ascii=False))
            (f / "page.html").write_text(page_html(r["blocks"], title, r["page"], lang), encoding="utf-8")
    print(*n.items(), sep="\n")


if __name__ == "__main__":
    main()
