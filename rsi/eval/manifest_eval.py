#!/usr/bin/env python3
"""Run PyMuPDF find_tables and Docling on every page in sample_manifest.json and record how they
compare with each other and with the router's call. Writes sample_results.jsonl (one line per page,
resumable) and prints a per-slice summary. No labels are produced here: `label` stays null for the blind pass.

  /Users/dc/geha/.venv/bin/python rsi/eval/manifest_eval.py --limit 6          # smoke test
  /Users/dc/geha/.venv/bin/python rsi/eval/manifest_eval.py --workers 3        # full run (resumes)
  /Users/dc/geha/.venv/bin/python rsi/eval/manifest_eval.py --summary          # summary of existing results

Per page it records:
  pymupdf / docling : table count, normalised 0-1000 boxes, and text recall/precision of the table's cell text
                      against the PDF words inside the box (cell text vs region text)
  detectors         : none_both | docling_only | pymupdf_only | agree (same count, every box IoU>=0.5) | disagree
  router_vs_detectors: agree | router_false_positive (router=table, both none) | router_miss_candidate
                      (router!=table, a detector found one) | router_table_one_detector
Run with an interpreter that has pymupdf and docling (the geha venv). Docling runs with OCR off.
"""
from __future__ import annotations

import argparse
import collections
import json
import multiprocessing as mp
import re
import signal
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "sample_manifest.json"
RESULTS = HERE / "sample_results.jsonl"
IOU_MATCH = 0.5

_conv = None  # one Docling converter per worker process


def norm(s: str) -> str:
    return re.sub(r"[^\w%$.\-/]", "", s.lower())


def key_of(r: dict) -> str:
    return f"{r['dedup_key']}"


def norm_box(bb, w, h):
    return [max(0, min(1000, round(v))) for v in (bb[0] / w * 1000, bb[1] / h * 1000, bb[2] / w * 1000, bb[3] / h * 1000)]


def iou(a, b) -> float:
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def region_tokens(page, box) -> list[str]:
    import pymupdf

    r = page.rect
    clip = pymupdf.Rect(r.x0 + box[0] / 1000 * r.width - 2, r.y0 + box[1] / 1000 * r.height - 2,
                        r.x0 + box[2] / 1000 * r.width + 2, r.y0 + box[3] / 1000 * r.height + 2)
    return [norm(w[4]) for w in page.get_text("words", clip=clip) if norm(w[4])]


def recall_precision(cell_text: list[str], region: list[str]) -> tuple[float, float]:
    ch = collections.Counter(norm(w) for t in cell_text for w in t.split() if norm(w))
    cr = collections.Counter(region)
    inter = sum((ch & cr).values())
    return round(inter / max(1, sum(cr.values())), 3), round(inter / max(1, sum(ch.values())), 3)


def pymupdf_tables(page) -> list[dict]:
    out = []
    for t in page.find_tables().tables:
        box = norm_box(t.bbox, page.rect.width, page.rect.height)
        cells = [c for row in t.extract() for c in row if c]
        rec, prec = recall_precision(cells, region_tokens(page, box))
        out.append({"box": box, "rows": t.row_count, "cols": t.col_count, "recall": rec, "precision": prec})
    return out


def docling_tables(pdf: Path, pno: int, page) -> list[dict]:
    global _conv
    if _conv is None:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        opts = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
        _conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    d = _conv.convert(str(pdf), page_range=(pno, pno)).document
    out = []
    for t in d.tables:
        for prov in t.prov:
            if prov.page_no != pno:
                continue
            size = d.pages[prov.page_no].size
            bb = prov.bbox.to_top_left_origin(size.height)
            box = norm_box((bb.l, bb.t, bb.r, bb.b), size.width, size.height)
            cells = [(c.text or "").strip() for c in (getattr(t.data, "table_cells", []) or []) if (c.text or "").strip()]
            rec, prec = recall_precision(cells, region_tokens(page, box))
            out.append({"box": box, "rows": t.data.num_rows, "cols": t.data.num_cols, "recall": rec, "precision": prec})
    return out


def detector_agreement(py: list[dict], dl: list[dict]) -> str:
    if not py and not dl:
        return "none_both"
    if dl and not py:
        return "docling_only"
    if py and not dl:
        return "pymupdf_only"
    if len(py) != len(dl):
        return "disagree"
    free = list(dl)
    for p in py:
        best = max(free, key=lambda d: iou(p["box"], d["box"]), default=None)
        if best is None or iou(p["box"], best["box"]) < IOU_MATCH:
            return "disagree"
        free.remove(best)
    return "agree"


def router_vs_detectors(rec: dict, agreement: str) -> str:
    router_table = rec["router_category"] == "native_tables"
    if router_table and agreement == "none_both":
        return "router_false_positive"
    if not router_table and agreement != "none_both":
        return "router_miss_candidate"
    if router_table and agreement in ("docling_only", "pymupdf_only"):
        return "router_table_one_detector"
    return "agree"


class _Timeout(Exception):
    pass


def _alarm(_s, _f):
    raise _Timeout()


def judge_page(args: tuple[dict, int]) -> dict:
    import pymupdf

    rec, timeout = args
    base = {k: rec[k] for k in ("slice", "split", "rel_path", "page", "doc_id", "dedup_key", "router_category",
                                "router_stratum", "docling_table_count")}
    base["label"] = None
    t0 = time.time()
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(timeout)
    try:
        pdf = ROOT / rec["rel_path"]
        with pymupdf.open(pdf) as doc:
            page = doc[rec["page"] - 1]
            py = pymupdf_tables(page)
            dl = docling_tables(pdf, rec["page"], page)
        ag = detector_agreement(py, dl)
        base.update(pymupdf=py, docling=dl, detectors=ag, router_vs_detectors=router_vs_detectors(rec, ag), error=None)
    except _Timeout:
        base.update(pymupdf=None, docling=None, detectors="error", router_vs_detectors="error", error=f"timeout>{timeout}s")
    except Exception as exc:  # noqa: BLE001 - recorded per page, run continues
        base.update(pymupdf=None, docling=None, detectors="error", router_vs_detectors="error", error=f"{type(exc).__name__}: {exc}"[:200])
    finally:
        signal.alarm(0)
    base["seconds"] = round(time.time() - t0, 1)
    return base


def summarise(rows: list[dict]) -> None:
    print(f"\n{len(rows)} pages judged")
    for title, field in (("detectors", "detectors"), ("router vs detectors", "router_vs_detectors")):
        print(f"\n{title} by slice")
        slices = sorted({r["slice"] for r in rows})
        vals = sorted({r[field] for r in rows})
        print(f"{'slice':32s}" + "".join(f"{v[:22]:>24s}" for v in vals))
        for s in slices:
            c = collections.Counter(r[field] for r in rows if r["slice"] == s)
            print(f"{s:32s}" + "".join(f"{c.get(v, 0):>24d}" for v in vals))
    secs = [r["seconds"] for r in rows]
    print(f"\ntime/page: mean {sum(secs)/len(secs):.1f}s, max {max(secs):.1f}s, errors {sum(1 for r in rows if r['error'])}")


def load_results() -> list[dict]:
    return [json.loads(l) for l in RESULTS.read_text().splitlines() if l.strip()] if RESULTS.exists() else []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="only the first N pending pages (smoke test)")
    ap.add_argument("--slice", help="only this slice")
    ap.add_argument("--split", choices=["tune", "heldout"], help="only this split")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=180, help="per-page seconds")
    ap.add_argument("--summary", action="store_true", help="summarise existing results and exit")
    a = ap.parse_args()
    if a.summary:
        summarise(load_results())
        return 0
    pages = json.loads(MANIFEST.read_text())["pages"]
    done = {key_of(r) for r in load_results()}
    todo = [p for p in pages if key_of(p) not in done and (not a.slice or p["slice"] == a.slice)
            and (not a.split or p["split"] == a.split)]
    if a.limit:
        todo = todo[: a.limit]
    print(f"{len(done)} done, {len(todo)} to run with {a.workers} workers")
    t0 = time.time()
    with mp.get_context("spawn").Pool(a.workers) as pool, RESULTS.open("a") as out:
        for i, r in enumerate(pool.imap_unordered(judge_page, [(p, a.timeout) for p in todo]), 1):
            out.write(json.dumps(r) + "\n")
            out.flush()
            if i % 10 == 0 or i == len(todo):
                print(f"  {i}/{len(todo)}  {time.time() - t0:.0f}s elapsed")
    summarise(load_results())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
