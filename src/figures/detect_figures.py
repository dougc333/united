"""Figure detection pass: per-page raster-image and vector-graphic metrics for every PDF.

Writes one JSON line per page to OUT (resumable, one record per PDF finished):
  {pdf, page, w, h, n_img, img_frac, n_draw, n_rect, n_line, n_curve, draw_frac, is_figure}
`is_figure` is a first-pass rule; the raw metrics are kept so thresholds can be tuned
without re-reading the PDFs.  Usage:
  bin/py src/figures/detect_figures.py [--workers 8] [--limit N]
"""
import argparse, json, os, sys, time
from multiprocessing import Pool
import fitz

ROOT = "/Users/dc/united"
OUT = f"{ROOT}/table-extraction/figure-detection.jsonl"
MIN_IMG_FRAC = 0.04      # one image covering >=4% of the page (logos are smaller)
MIN_DRAW = 25            # vector items on the page
MIN_DRAW_FRAC = 0.06     # union box of drawings covers >=6% of the page
MIN_CURVES = 4           # charts have curves/many rects; ruled tables are mostly lines


def page_metrics(pg):
    r = pg.rect; area = max(r.width * r.height, 1.0)
    imgs = [i for i in pg.get_image_info() if i.get("bbox")]
    img_frac = max([(fitz.Rect(i["bbox"]) & r).get_area() / area for i in imgs], default=0.0)
    # geha rule (figure_segmentation._embedded_pdf_image_regions): area>=4%, width>=30%, height>=8%
    geha_img = 0; max_w = max_h = 0.0
    for i in imgs:
        b = fitz.Rect(i["bbox"]) & r
        w, h = b.width / r.width, b.height / r.height
        max_w, max_h = max(max_w, w), max(max_h, h)
        if b.get_area() / area >= 0.04 and w >= 0.30 and h >= 0.08: geha_img += 1
    n_rect = n_line = n_curve = 0
    box = None
    fills = set()
    dr = pg.get_drawings()
    for d in dr:
        if d.get("fill") is not None:
            fills.add(tuple(round(x, 1) for x in d["fill"]))
        for it in d["items"]:
            k = it[0]
            if k == "re" or k == "qu": n_rect += 1
            elif k == "l": n_line += 1
            elif k == "c": n_curve += 1
        rr = d.get("rect")
        if rr is not None and not rr.is_empty:
            box = rr if box is None else box | rr
    draw_frac = ((box & r).get_area() / area) if box is not None else 0.0
    n_draw = n_rect + n_line + n_curve
    # Strict vector rule, tuned on 200 hand-labelled pages: directory/drug-list/benefit-table pages
    # (many rules, one or two fill colours) are excluded by needing >=3 distinct fill colours and >=50 curves.
    vec = n_curve >= 50 and len(fills) >= 3 and draw_frac >= 0.10
    return {"w": round(r.width), "h": round(r.height), "n_img": len(imgs), "img_frac": round(img_frac, 3), "img_w": round(max_w, 3), "img_h": round(max_h, 3), "n_geha_img": geha_img,
            "n_draw": n_draw, "n_rect": n_rect, "n_line": n_line, "n_curve": n_curve,
            "draw_frac": round(draw_frac, 3), "n_fills": len(fills), "is_figure": bool(geha_img > 0 or vec)}


def do_pdf(path):
    rel = os.path.relpath(path, ROOT)
    rows = []
    try:
        doc = fitz.open(path)
        for i in range(len(doc)):
            try:
                m = page_metrics(doc[i])
            except Exception as e:
                m = {"error": f"{type(e).__name__}: {e}"[:120]}
            rows.append({"pdf": rel, "page": i + 1, **m})
        doc.close()
    except Exception as e:
        rows.append({"pdf": rel, "page": 0, "error": f"{type(e).__name__}: {e}"[:120]})
    return rel, rows


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    inv = json.load(open(f"{ROOT}/pdf_inventory.json"))
    paths = sorted(s["path"] for s in inv["summaries"] if "/.venv/" not in s["path"])
    done = set()
    if os.path.exists(a.out):
        for line in open(a.out):
            try: done.add(json.loads(line)["pdf"])
            except Exception: pass
    todo = [p for p in paths if os.path.relpath(p, ROOT) not in done]
    if a.limit: todo = todo[:a.limit]
    print(f"{len(paths)} pdfs, {len(done)} done, {len(todo)} to do", flush=True)
    t0 = time.time(); n = pages = figs = 0
    with open(a.out, "a") as out, Pool(a.workers) as pool:
        for rel, rows in pool.imap_unordered(do_pdf, todo, chunksize=1):
            for r in rows: out.write(json.dumps(r) + "\n")
            out.flush(); n += 1; pages += len(rows); figs += sum(1 for r in rows if r.get("is_figure"))
            if n % 100 == 0:
                print(f"{n}/{len(todo)} pdfs {pages} pages {figs} figure pages {pages/(time.time()-t0):.0f} pages/s", flush=True)
    print(f"finished: {n} pdfs, {pages} pages, {figs} figure pages in {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
