"""What is wrong with a page's tables, in words the AI can act on. Used in the correction loop, so that a page can't pass while its tables don't fit the PDF.

problems(): `fail` must be fixed (rows or columns that don't fit the PDF, a drawn table written as text); `hints` are places that may be a table without drawn lines.
"""
import json
import re
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf

from blocks import segments_of
from read_pymupdf import words_on
from table_review import grids, review


_DRUG = re.compile(r"(?<!\n)(- Tier \d(?:; ?(?:\^|\*|Brand OTC and Generic|(?:Medical|Members|Minimum|Maximum|Diagnosis)[^;\n]*(?=;)|[A-Z0-9]{2,5}(?![a-z])))*) (?=\S)")


def drug_lines(blocks):
    """Cells that hold a list of drugs get one drug a line. Returns new blocks and the ids of the tables it changed."""
    out, changed = [], []
    for b in blocks:
        if b["type"] == "table":
            rows = [[_DRUG.sub(r"\1\n", c) if len(re.findall(r"- Tier \d", c)) >= 2 else c for c in r] for r in b["rows"]]
            if rows != b["rows"]:
                changed.append(b.get("id"))
                b = {**b, "rows": rows}
        out.append(b)
    return out, changed


def side_by_side(words, tables):
    """Runs of printed lines set in the same two or more columns with short pieces, outside every table: probably a table without lines."""
    boxes = [pymupdf.Rect(t["box"]) + (-4, -4, 4, 4) for t in tables if t.get("box")]
    segs = [s for s in segments_of(words) if not s.get("contents")]
    segs = [s for s in segs if not any(b.contains(pymupdf.Point((s["left"] + s["right"]) / 2, (s["top"] + s["bottom"]) / 2)) for b in boxes)]
    lines = []
    for s in sorted(segs, key=lambda s: s["top"]):
        mate = next((l for l in lines[-6:] if abs(l[0]["top"] - s["top"]) < 0.5 * s["size"]), None)
        mate.append(s) if mate else lines.append([s])
    pairs = []
    for l in lines:
        l.sort(key=lambda s: s["left"])
        if len(l) >= 2 and not re.fullmatch(r"\W*|\d{1,3}[.)]?", l[0]["text"]):
            pairs.append((l[1]["left"], l))
    runs, used = [], set()
    for k, (x, l) in enumerate(pairs):
        if k in used:
            continue
        run = [k]
        for j in range(k + 1, len(pairs)):
            if j not in used and abs(pairs[j][0] - x) < 5 and pairs[j][1][0]["top"] - pairs[run[-1]][1][0]["top"] < 90:
                run.append(j)
        ls = [pairs[j][1] for j in run]
        if len(run) >= 3 or len(run) == 2 and all(re.search(r":$", l[0]["text"]) for l in ls):
            used |= set(run)
            # two columns of prose have full lines on both sides; a table has short pieces on at least one
            wide = [st.median(s["right"] - s["left"] for s in side) / max(1, max(s["right"] for s in side) - min(s["left"] for s in side)) for side in ([l[0] for l in ls], [l[1] for l in ls])]
            size = [st.median(len(l[c]["text"]) for l in ls) for c in (0, 1)]
            if min(size) <= 30 and not (min(wide) > 0.85 and min(size) > 18):
                runs.append(ls)
    return runs


def problems(page_pdf, blocks, sound=True, rtl=False):
    out = {"fail": [], "hints": []}
    if not sound:
        return out
    for b in blocks:
        for text in [c for r in b["rows"] for c in r] if b["type"] == "table" else [b.get("text") or ""]:
            n = len(re.findall(r"\bTier \d\b(?!\s*:)", text))
            if n >= 4 and text.count("\n") < n - 2:
                out["fail"].append(f"[{b.get('id', '?')}] holds {n} drugs in one {'cell' if b['type'] == 'table' else 'paragraph'} (\"{text[:40]}\"); put each drug in a row of its own")
    tables = [b for b in blocks if b["type"] == "table"]
    with pymupdf.open(page_pdf) as doc:
        page = doc[0]
        words = words_on(page)[0]
        for t in tables:
            verdict, why, _ = review([list(r) for r in t["rows"]], t.get("box"), words, page, rtl)
            if verdict == "wrong":
                out["fail"].append(f"table [{t.get('id', '?')}]: " + "; ".join(why[:4]))
        for box, nr, nc, _ in grids(page) if page.get_drawings() else []:
            r = pymupdf.Rect(box)
            inside = [w for w in words if r.x0 <= (w[0] + w[2]) / 2 <= r.x1 and r.y0 <= (w[1] + w[3]) / 2 <= r.y1]
            if len(inside) >= 12 and not any(t.get("box") is None or (r & pymupdf.Rect(t["box"])).get_area() > 0.3 * r.get_area() for t in tables):
                out["fail"].append(f"the PDF draws a table of {nr} rows and {nc} columns starting \"{' '.join(w[4] for w in inside[:6])}\"; the HTML has it as text")
        for ls in side_by_side(words, tables):
            out["hints"].append(f"{len(ls)} lines from \"{ls[0][0]['text'][:40]} | {ls[0][1]['text'][:30]}\" are printed side by side in columns; if that is a table, the HTML should have it as one")
    return out


def _page(f):
    try:
        kept = json.loads((f.parent / "check.json").read_text())
        return [f.parts[-3], f.parts[-2], problems(f.parent / "page.pdf", json.loads(f.read_text()), kept.get("text_layer_sound", True), kept["language"] in ("ar", "fa", "ur", "he"))]
    except Exception as e:
        return [f.parts[-3], f.parts[-2], {"fail": [f"could not be checked: {type(e).__name__}: {e}"], "hints": []}]


if __name__ == "__main__":  # all finished pages of a run: python table_notes.py <out folder>
    base = Path(sys.argv[1])
    with ProcessPoolExecutor(4) as pool:
        found = list(pool.map(_page, sorted(base.glob("*/page-*/blocks.json")), chunksize=20))
    (base / "table_notes.json").write_text(json.dumps(found, ensure_ascii=False))
    bad = [x for x in found if x[2]["fail"]]
    print(len(found), "pages;", len(bad), "with a table that doesn't fit;", sum(bool(x[2]["hints"]) for x in found), "with lines that may be a table")
    for d, p, r in bad:
        print("  ", d[:44], p, r["fail"][0][:150])
