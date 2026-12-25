"""One shared record of the blocks on every page, from Opus, the Colab model and Docling, and the comparison of the three. Uses no model.

    /Users/dc/geha/.venv/bin/python records.py test

Needs docling_run.py first. Writes records/<set>/pages/<document>/page-NNN.json and records/<set>/index.json (scores; the page http://localhost:8521/boxes
reads both). A block: id, order, type (heading, paragraph, item, table, footer, figure), level, marker, text, box [x0, y0, x1, y1] in points from the
top-left of the page or null, box_from (who found the box), and for a table: rows, cols, header_rows, merged and cells (r, c, rowspan, colspan, text, header, box).

Scores against the PDF itself, where it has text of its own (words nobody can see on the page, such as white on white, don't count):
  words found      share of the PDF's words that are in the reader's text
  words not in PDF share of the reader's words that the PDF doesn't have
  box fits         share of text blocks with a box whose box holds the same words as the block (at least 80% the same)
  words in a box   share of the PDF's words that lie in some block's box
Between two readers: share of blocks with a partner, and for partners the same type, the box overlap and the same order. Agreement isn't correctness.
"""
import collections, json, os, re, statistics as st, sys, tarfile, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pymupdf
from lxml import html
from load import tokens

HERE = Path(__file__).resolve().parent
READERS = ("opus", "colab", "docling")
LABEL = {"title": "heading", "section_header": "heading", "list_item": "item", "checkbox_selected": "item", "checkbox_unselected": "item", "page_footer": "footer", "page_header": "footer",
         "table": "table", "document_index": "table", "picture": "figure", "chart": "figure"}
low = lambda s: [t.lower() for t in tokens(s or "")]


def table(rows):
    """Our rows with << and ^^ as cells."""
    cells = []
    for i, r in enumerate(rows):
        for j, c in enumerate(r):
            if c == "<<" and j or c == "^^" and i: continue
            wide = next((k for k in range(1, len(r) - j) if r[j + k] != "<<"), len(r) - j)
            tall = next((k for k in range(1, len(rows) - i) if j >= len(rows[i + k]) or rows[i + k][j] != "^^"), len(rows) - i)
            cells.append({"r": i, "c": j, "rowspan": tall, "colspan": wide, "text": " ".join((c or "").split()), "header": i == 0 and any(x.strip() for x in rows[0]), "box": None})
    empty_top = bool(rows) and not any(x.strip() for x in rows[0])  # an empty first row says: no heading row is printed
    if empty_top: cells = [{**c, "r": c["r"] - 1} for c in cells if c["r"]]
    return shape(cells)


def shape(cells):
    return {"rows": max((c["r"] + c["rowspan"] for c in cells), default=0), "cols": max((c["c"] + c["colspan"] for c in cells), default=0),
            "header_rows": len({c["r"] for c in cells if c["header"]}), "merged": sum(c["rowspan"] > 1 or c["colspan"] > 1 for c in cells), "cells": cells}


def ours(blocks, source):
    """Blocks in the pipeline's form (Opus and Colab). source(block) gives (box, who found it)."""
    out = []
    for b in blocks:
        if b["type"] == "watermark": continue
        box, who = source(b)
        t = b["type"]; sizes = sorted({round(x.get("size") or 0) for x in blocks if x["type"] == "heading"}, reverse=True)
        level = b.get("level", 1) if t == "item" else b.get("level_set") or min(3, 1 + sizes.index(round(b.get("size") or 0))) if t == "heading" else None
        r = {"id": b["id"], "order": len(out) + 1, "type": t, "level": level, "marker": b.get("marker") if t == "item" else None, "text": b.get("text") or "", "box": box, "box_from": who}
        if b.get("fitted"): r["fitted_box"] = b["fitted"]
        if t == "table": r["table"] = table(b["rows"])
        out.append(r)
    return out


def docling(items):
    out = []
    for i in items:
        t = LABEL.get(i["label"], "paragraph")
        r = {"id": f"d{len(out) + 1}", "order": len(out) + 1, "type": t, "label": i["label"], "level": 1 if i["label"] == "title" else min(3, (i.get("level") or 1)) if t == "heading" else max(1, i["depth"] - 1) if t == "item" else None,
             "marker": i.get("marker") if t == "item" else None, "text": i["text"], "box": i["box"], "box_from": "found by Docling"}
        if t == "table": r["table"] = shape(i.get("cells") or []); r["text"] = ""
        out.append(r)
    return out


def words(b): return low((b.get("marker") or "") + " " + (" ".join(c["text"] for c in b["table"]["cells"]) if b["type"] == "table" else b["text"]))


def f1(a, b):
    a, b = collections.Counter(a), collections.Counter(b); both = sum((a & b).values())
    return 2 * both / max(1, sum(a.values()) + sum(b.values()))


def iou(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0: return 0.0
    area = lambda x: (x[2] - x[0]) * (x[3] - x[1]); return w * h / (area(a) + area(b) - w * h)


def pairs(A, B):
    """Partners between two readers: the same words (half of them at least), nearest in place if a text stands twice."""
    A, B = [b for b in A if b["type"] != "figure"], [b for b in B if b["type"] != "figure"]; WA, WB = [words(b) for b in A], [words(b) for b in B]
    c = sorted(((f1(x, y) + 0.2 * (iou(a["box"], b["box"]) if a["box"] and b["box"] else 0) - 0.001 * abs(i - j), i, j) for i, (a, x) in enumerate(zip(A, WA)) for j, (b, y) in enumerate(zip(B, WB)) if x and y and f1(x, y) >= 0.5), reverse=True)
    ia, jb, out = set(), set(), []
    for _, i, j in c:
        if i not in ia and j not in jb: ia.add(i); jb.add(j); out.append((A[i], B[j]))
    return sorted(out, key=lambda p: p[0]["order"]), [b for i, b in enumerate(A) if i not in ia], [b for j, b in enumerate(B) if j not in jb]


def compare(A, B):
    P, onlya, onlyb = pairs(A, B); n = len(P)
    both = [iou(a["box"], b["box"]) for a, b in P if a["box"] and b["box"]]
    turned = sum(P[i][1]["order"] > P[j][1]["order"] for i in range(n) for j in range(i + 1, n)); all_ = n * (n - 1) // 2
    return {"partners": n, "only_first": [b["id"] for b in onlya], "only_second": [b["id"] for b in onlyb], "pairs": [[a["id"], b["id"]] for a, b in P], "same_type": sum(a["type"] == b["type"] for a, b in P),
            "type_differs": [[a["id"], b["id"], a["type"], b["type"]] for a, b in P if a["type"] != b["type"]], "overlap": round(st.mean(both), 3) if both else None, "boxes": len(both),
            "overlap_sum": round(sum(both), 2), "order_pairs": all_, "order_same": all_ - turned}


def score(blocks, own):
    """Against the PDF's own words: own is [(x0, y0, x1, y1, word)]."""
    text = [b for b in blocks if b["type"] != "figure"]; mine, pdf = collections.Counter(t for b in text for t in words(b)), collections.Counter(t for w in own for t in low(w[4]))
    flat, whole = "".join(t for b in text for t in words(b)), "".join(t for w in own for t in low(w[4]))
    missing = sum(n for t, n in (pdf - mine).items() if not (len(t) > 3 and t in flat)); extra = sum(n for t, n in (mine - pdf).items() if not (len(t) > 3 and t in whole))
    mid = [((w[0] + w[2]) / 2, (w[1] + w[3]) / 2, low(w[4])) for w in own]; inside = lambda x, y, b, s=1.5: b[0] - s <= x <= b[2] + s and b[1] - s <= y <= b[3] + s
    fits = boxed = 0
    for b in text:
        b.pop("fit", None); W = words(b)
        if not W or not b["box"]: continue
        boxed += 1; b["fit"] = round(f1(W, [t for x, y, ts in mid if inside(x, y, b["box"]) for t in ts]), 2); fits += b["fit"] >= 0.8
    have = [b["box"] for b in text if b["box"]]
    return {"pdf_words": sum(pdf.values()), "missing": missing, "words": sum(mine.values()), "extra": extra, "blocks": sum(bool(words(b)) for b in text), "boxed": boxed, "fits": fits,
            "in_box": sum(any(inside(x, y, b) for b in have) for x, y, ts in mid if ts), "located": sum(bool(ts) for _, _, ts in mid)}


def one(job):
    name, p, colab, now = job; k = f"{p['document']}/page-{p['page']:03d}"; base = HERE / "records" / name; page = {k_: p.get(k_) for k_ in ("document", "page", "rel_path", "title", "size", "language")}
    R, notes = {}, {}
    f = HERE / "claude" / name / k / "blocks.json"
    if f.exists():
        B = json.loads(f.read_text()); g = f.with_name("boxes.json"); later = json.loads(g.read_text()) if g.exists() else None
        if later and later["sign"] != [b["id"] + (b["text"] or "")[:40] for b in B]: later = None
        def src(b):
            if b.get("box_from") == "opus": return b["box"], "found by Opus"
            if later and later["boxes"].get(b["id"]): return later["boxes"][b["id"]], "found by Opus, asked afterwards"
            if b.get("box"): b["fitted"] = b["box"]
            return None, "none"
        R["opus"] = ours(B, src)
    else: notes["opus"] = "not read by Opus"
    if colab:
        root = html.document_fromstring((HERE / "data" / name / k / "before.html").read_text(encoding="utf-8")); draft = {tuple(map(float, e.get("data-box").split(","))) for e in root.iter() if e.get("data-box")}
        seen = collections.Counter(tuple(map(float, b["box"])) for b in colab if b.get("box")); reader = p["reader"] or ""
        def src(b):
            if not b.get("box"): return None, "none"
            t = tuple(map(float, b["box"]))
            if reader.startswith("vision"): return b["box"], "found by the Colab model"
            if b["type"] == "figure": return b["box"], "found by our code"
            if seen[t] > 1: return b["box"], "first draft, one box for two blocks"
            if reader == "docling": return b["box"], "from Docling, in the Colab run"
            return b["box"], "first draft, kept" if t in draft else "first draft, boxes joined"
        R["colab"] = ours(colab, src)
    else: notes["colab"] = "the Colab run ended in an error on this page"
    f = base / "docling" / f"{k}.json"
    if f.exists():
        d = json.loads(f.read_text())
        if d.get("error"): notes["docling"] = d["error"]
        else: R["docling"] = docling(d["items"])
    else: notes["docling"] = "not read yet"
    with pymupdf.open(HERE.parent / p["rel_path"]) as d:
        pg = d[p["page"] - 1]
        if pg.rotation: pg.remove_rotation()
        pix = pg.get_pixmap(dpi=100, colorspace=pymupdf.csGRAY, annots=True); z = 100 / 72; dots = pix.samples
        def seen_on_page(w):
            """False for words nobody can see, such as white letters on white: the picture is one flat color there."""
            x0, x1 = max(0, int(w[0] * z)), min(pix.width, int(w[2] * z) + 1); y0, y1 = max(0, int(w[1] * z)), min(pix.height, int(w[3] * z) + 1)
            v = [c for y in range(y0, y1) for c in dots[y * pix.stride + x0:y * pix.stride + x1]]
            return bool(v) and max(v) - min(v) > 12
        every = [w[:5] for w in pg.get_text("words")]; own = [w for w in every if seen_on_page(w)]
        try: drawn = [{"rows": t.row_count, "cols": t.col_count, "box": [round(v, 1) for v in t.bbox]} for t in pg.find_tables(strategy="lines_strict").tables if t.row_count > 1 and t.col_count > 1]
        except Exception: drawn = []
    pdf = collections.Counter(t for w in own for t in low(w[4])); best = max((sum((pdf & collections.Counter(t for b in v for t in words(b))).values()) / max(1, sum(pdf.values())) for v in R.values()), default=0)
    usable = sum(pdf.values()) >= 15 and best >= 0.7
    if usable and now:  # words in pictures: a PDF with far less text than every reader found can't be used either
        usable = sum(pdf.values()) >= 0.5 * st.median([sum(len(words(b)) for b in v) for v in R.values()] or [0])
    S = {r: score(v, own) for r, v in R.items()} if usable else {}
    C = {f"{a}-{b}": compare(R[a], R[b]) for a, b in (("opus", "colab"), ("opus", "docling"), ("colab", "docling")) if a in R and b in R}
    shapes = {r: [[b["table"][x] for x in ("rows", "cols", "header_rows", "merged")] for b in v if b["type"] == "table"] for r, v in R.items()}
    out = base / "pages" / f"{k}.json"; out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({**page, "readers": R, "notes": notes, "pdf_text_usable": usable, "invisible_words": len(every) - len(own), "drawn_tables": drawn, "scores": S, "compare": C}, ensure_ascii=False))
    froms = {r: dict(collections.Counter(b["box_from"] for b in v if b["type"] != "figure")) for r, v in R.items()}
    lean = lambda c: {x: c[x] for x in ("partners", "same_type", "overlap_sum", "boxes", "order_pairs", "order_same")} | {"only_first": len(c["only_first"]), "only_second": len(c["only_second"])}
    return {"key": k, **page, "usable": usable, "invisible": len(every) - len(own), "notes": notes, "scores": S, "compare": {x: lean(c) for x, c in C.items()}, "tables": shapes, "drawn": [[d["rows"], d["cols"]] for d in drawn],
            "blocks": {r: sum(b["type"] != "figure" for b in v) for r, v in R.items()}, "box_from": froms}


def main(name):
    t = time.time(); idx = json.loads((HERE / "data" / name / "index.json").read_text())["pages"]; colab = {}
    with tarfile.open(HERE / "incoming" / name / f"results_{name}.tar.gz") as tar:
        for m in tar:
            if x := re.fullmatch(r"(?:\./)?([^/]+/page-\d+)/blocks\.json", m.name): colab[x[1]] = json.load(tar.extractfile(m))
    with ProcessPoolExecutor(4) as pool: rows = list(pool.map(one, [(name, p, colab.get(f"{p['document']}/page-{p['page']:03d}"), True) for p in idx], chunksize=6))
    reviews = json.loads((HERE / f"reviews/{name}.json").read_text()); whole = {k.split("/")[0] for k, v in reviews.items() if v.get("leave_out") == "document"}
    for r in rows: r["left_out"] = r["document"] in whole or bool(reviews.get(r["key"], {}).get("leave_out"))
    same = [r for r in rows if not r["left_out"] and all(x in r["blocks"] for x in READERS)]  # the same pages for all three
    use = [r for r in same if r["usable"]]; add = lambda r, k: sum(x["scores"][r][k] for x in use)
    total = {"pages": len(same), "with_text": len(use), "readers": {}, "pairs": {}}
    for r in READERS:
        if not use: continue
        T = [x for x in same if x["tables"].get(r)]; froms = collections.Counter()
        for x in same: froms.update(x["box_from"][r])
        total["readers"][r] = {"blocks": sum(x["blocks"][r] for x in same), "words_found": 1 - add(r, "missing") / add(r, "pdf_words"), "words_extra": add(r, "extra") / max(1, add(r, "words")), "box_fits": add(r, "fits") / max(1, add(r, "boxed")),
                               "in_box": add(r, "in_box") / max(1, add(r, "located")), "no_box": froms.get("none", 0), "tables": sum(len(x["tables"][r]) for x in T), "box_from": dict(froms)}
    for c in ("opus-colab", "opus-docling", "colab-docling"):
        X = [x["compare"][c] for x in same]; n = lambda k: sum(x[k] for x in X); a, b = c.split("-")
        if X: total["pairs"][c] = {"partners": 2 * n("partners") / max(1, sum(x["blocks"][a] + x["blocks"][b] for x in same)), "same_type": n("same_type") / max(1, n("partners")), "overlap": n("overlap_sum") / max(1, n("boxes")), "order": n("order_same") / max(1, n("order_pairs"))}
    out = HERE / "records" / name / "index.json"; part = out.with_suffix(".part"); part.write_text(json.dumps({"set": name, "made": time.strftime("%Y-%m-%d %H:%M"), "total": total, "pages": rows}, ensure_ascii=False)); os.replace(part, out)
    print(f"{len(rows)} pages in {time.time() - t:.0f} s; read by all three and not left out: {len(same)}, with usable PDF text: {len(use)}")
    for r, v in total["readers"].items(): print(r, {k: round(x, 3) if isinstance(x, float) else x for k, x in v.items()})
    for r, v in total["pairs"].items(): print(r, {k: round(x, 3) for k, x in v.items()})


if __name__ == "__main__": main(sys.argv[1])
