#!/usr/bin/env python3
"""Blind review UI for rsi/eval/sample_manifest.json.

  /Users/dc/geha/.venv/bin/python rsi/eval/review_ui/server.py [--port 8795]   ->  http://127.0.0.1:8795

Blind protocol: the page image and the plain PDF text are served freely. Router call, slice, detector boxes and
extracted tables are served only after the page has a label or a recorded "peek". Labels go to
rsi/eval/labels.json (separate from sample_results.jsonl). Page order is a seeded shuffle so slices cannot be guessed.
Needs pymupdf and docling (the geha venv).
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent
ROOT = EVAL.parents[1]
MANIFEST = EVAL / "sample_manifest.json"
RESULTS = EVAL / "sample_results.jsonl"
import os
LABELS = Path(os.environ.get("REVIEW_LABELS") or EVAL / "labels.json")
CACHE = EVAL / "cache"
PAGE_LABELS = {"table", "no_table", "unsure"}
DET_RATINGS = {"ok", "wrong", "missed", "na"}

_lock = threading.Lock()          # labels file
_docling_lock = threading.Lock()  # one Docling conversion at a time
_conv = None


def load_items() -> list[dict]:
    pages = json.loads(MANIFEST.read_text())["pages"]
    pages.sort(key=lambda p: hashlib.sha1(p["dedup_key"].encode()).hexdigest())  # blind, stable order
    for i, p in enumerate(pages):
        p["i"] = i
    return pages


ITEMS = load_items()


def load_results() -> dict[str, dict]:
    if not RESULTS.exists():
        return {}
    return {r["dedup_key"]: r for r in (json.loads(l) for l in RESULTS.read_text().splitlines() if l.strip())}


def load_labels() -> dict:
    return json.loads(LABELS.read_text()) if LABELS.exists() else {}


def save_label(key: str, patch: dict) -> dict:
    with _lock:
        labels = load_labels()
        cur = labels.get(key, {})
        cur.update(patch)
        cur["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        labels[key] = cur
        tmp = LABELS.with_suffix(".tmp")
        tmp.write_text(json.dumps(labels, indent=1))
        tmp.replace(LABELS)
        return cur


def unlocked(key: str) -> bool:
    e = load_labels().get(key)
    return bool(e and (e.get("label") or e.get("peeked")))


# ------------------------------------------------------------------ rendering / extraction
def page_png(item: dict, dpi: int) -> bytes:
    with pymupdf.open(ROOT / item["rel_path"]) as d:
        return d[item["page"] - 1].get_pixmap(dpi=dpi).tobytes("png")


def page_text(item: dict) -> str:
    with pymupdf.open(ROOT / item["rel_path"]) as d:
        return d[item["page"] - 1].get_text("text", sort=True)


def nbox(bb, w, h):
    return [max(0, min(1000, round(v))) for v in (bb[0] / w * 1000, bb[1] / h * 1000, bb[2] / w * 1000, bb[3] / h * 1000)]


def grid_html(grid: list[list[str]], header_rows: int = 0) -> str:
    out = ["<table>"]
    for r, row in enumerate(grid):
        tag = "th" if r < header_rows else "td"
        out.append("<tr>" + "".join(f"<{tag}>{html.escape((c or '').strip())}</{tag}>" for c in row) + "</tr>")
    out.append("</table>")
    return "".join(out)


def docling_html(t, nrows: int, ncols: int) -> str:
    """Rebuild the table from Docling's cells so row/column spans are kept."""
    cells = sorted(getattr(t.data, "table_cells", []) or [], key=lambda c: (c.start_row_offset_idx, c.start_col_offset_idx))
    rows: dict[int, list] = {}
    for c in cells:
        rows.setdefault(c.start_row_offset_idx, []).append(c)
    out = ["<table>"]
    for r in sorted(rows):
        out.append("<tr>")
        for c in rows[r]:
            tag = "th" if (c.column_header or c.row_header) else "td"
            rs, cs = c.end_row_offset_idx - c.start_row_offset_idx, c.end_col_offset_idx - c.start_col_offset_idx
            span = (f' rowspan="{rs}"' if rs > 1 else "") + (f' colspan="{cs}"' if cs > 1 else "")
            out.append(f"<{tag}{span}>{html.escape((c.text or '').strip())}</{tag}>")
        out.append("</tr>")
    out.append("</table>")
    return "".join(out)


def extract_tables(item: dict) -> dict:
    """PyMuPDF and Docling tables (box + rendered HTML) for one page; cached on disk."""
    global _conv
    cf = CACHE / f"tables-{item['dedup_key']}.json"
    if cf.exists():
        return json.loads(cf.read_text())
    pdf = ROOT / item["rel_path"]
    out = {"pymupdf": [], "docling": [], "error": None}
    try:
        with pymupdf.open(pdf) as d:
            page = d[item["page"] - 1]
            w, h = page.rect.width, page.rect.height
            for t in page.find_tables().tables:
                grid = t.extract()
                out["pymupdf"].append({"box": nbox(t.bbox, w, h), "rows": t.row_count, "cols": t.col_count,
                                       "html": grid_html(grid, 1)})
        with _docling_lock:
            if _conv is None:
                from docling.datamodel.base_models import InputFormat
                from docling.datamodel.pipeline_options import PdfPipelineOptions
                from docling.document_converter import DocumentConverter, PdfFormatOption

                _conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(
                    pipeline_options=PdfPipelineOptions(do_ocr=False, do_table_structure=True))})
            doc = _conv.convert(str(pdf), page_range=(item["page"], item["page"])).document
            for t in doc.tables:
                for prov in t.prov:
                    if prov.page_no != item["page"]:
                        continue
                    size = doc.pages[prov.page_no].size
                    bb = prov.bbox.to_top_left_origin(size.height)
                    out["docling"].append({"box": nbox((bb.l, bb.t, bb.r, bb.b), size.width, size.height),
                                           "rows": t.data.num_rows, "cols": t.data.num_cols,
                                           "html": docling_html(t, t.data.num_rows, t.data.num_cols)})
    except Exception as exc:  # noqa: BLE001 - shown in the UI
        out["error"] = f"{type(exc).__name__}: {exc}"[:300]
    if not out["error"]:
        CACHE.mkdir(exist_ok=True)
        cf.write_text(json.dumps(out))
    return out


# ------------------------------------------------------------------ HTTP
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def send(self, code: int, body: bytes, ctype: str = "application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def js(self, obj, code: int = 200):
        self.send(code, json.dumps(obj).encode())

    def item(self, seg: str):
        try:
            return ITEMS[int(seg)]
        except (ValueError, IndexError):
            return None

    def do_GET(self):  # noqa: N802
        path, _, q = self.path.partition("?")
        parts = [p for p in path.split("/") if p]
        if not parts:
            return self.send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if parts == ["api", "items"]:
            labels = load_labels()
            return self.js([{"i": p["i"], "split": p["split"], "file": Path(p["rel_path"]).name, "page": p["page"],
                             "label": labels.get(p["dedup_key"], {}).get("label"),
                             "peeked": bool(labels.get(p["dedup_key"], {}).get("peeked"))} for p in ITEMS])
        if len(parts) == 4 and parts[:2] == ["api", "item"]:
            it = self.item(parts[2])
            if not it:
                return self.js({"error": "no such item"}, 404)
            what, key = parts[3], it["dedup_key"]
            if what == "page.png":
                dpi = 110
                for kv in q.split("&"):
                    if kv.startswith("dpi="):
                        dpi = max(50, min(220, int(kv[4:] or 110)))
                return self.send(200, page_png(it, dpi), "image/png")
            if what == "text":
                return self.js({"text": page_text(it)})
            if what == "state":
                return self.js(load_labels().get(key, {}))
            if what == "warm":  # compute and cache the tables without returning them
                threading.Thread(target=extract_tables, args=(it,), daemon=True).start()
                return self.send(204, b"")
            if not unlocked(key):
                return self.js({"error": "label or peek first"}, 403)
            if what == "tables":
                return self.js(extract_tables(it))
            if what == "info":
                r = load_results().get(key, {})
                return self.js({"slice": it["slice"], "split": it["split"], "rel_path": it["rel_path"], "page": it["page"],
                                "router_category": it["router_category"], "router_stratum": it["router_stratum"],
                                "docling_precomputed": it["docling_table_count"], "detectors": r.get("detectors"),
                                "router_vs_detectors": r.get("router_vs_detectors")})
        return self.js({"error": "not found"}, 404)

    def do_POST(self):  # noqa: N802
        parts = [p for p in self.path.split("/") if p]
        if len(parts) == 4 and parts[:2] == ["api", "item"]:
            it = self.item(parts[2])
            if not it:
                return self.js({"error": "no such item"}, 404)
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            key = it["dedup_key"]
            if parts[3] == "peek":
                return self.js(save_label(key, {"peeked": True}))
            if parts[3] == "label":
                patch: dict = {}
                if "label" in body:
                    if body["label"] not in PAGE_LABELS | {None}:
                        return self.js({"error": "bad label"}, 400)
                    patch["label"] = body["label"]
                if "detectors" in body:
                    det = {k: v for k, v in body["detectors"].items() if k in ("pymupdf", "docling") and v in DET_RATINGS}
                    patch["detectors"] = det
                if "note" in body:
                    patch["note"] = str(body["note"])[:500]
                return self.js(save_label(key, patch))
        return self.js({"error": "not found"}, 404)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8795)
    a = ap.parse_args()
    print(f"{len(ITEMS)} pages; labels -> {LABELS}\nhttp://127.0.0.1:{a.port}")
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
