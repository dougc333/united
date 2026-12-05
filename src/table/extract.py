#!/usr/bin/env python3
"""Extract PDF tables as CSV, HTML, and Markdown using PyMuPDF, Docling, or MinerU.

    bin/py src/table/extract.py --engine pymupdf --workers 8
    bin/py src/table/extract.py --engine docling --workers 2 --limit 3
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCAN = ROOT / "pymupdf-table-scan" / "pdfs-with-tables.json"
OUT = ROOT / "table-extraction"
for _p in (ROOT / "src", ROOT / "src" / "dedup"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import boxes  # noqa: E402
import detector_config  # noqa: E402
MINERU_KIT = os.environ.get("MINERU_KIT") or shutil.which("mineru-kit") or str(Path.home() / ".local/share/uv/tools/mineru/bin/mineru-kit")


# ---------------------------------------------------------------- formatting helpers
def safe(name: str) -> str:
    return re.sub(r"[^\w.\-]+", "_", name)[:120]


def tasks(limit: int | None, groups: tuple[str, ...]) -> list[dict]:
    rows = [r for r in json.loads(SCAN.read_text()) if r["group"][:8] in groups]
    rows.sort(key=lambda r: (r["group"], r["document_id"]))
    return rows[:limit] if limit else rows


def clean_rows(rows: list[list]) -> list[list[str]]:
    return [[re.sub(r"\s+", " ", str(c or "")).strip() for c in row] for row in rows]


def to_csv(rows: list[list[str]]) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue()


def to_html(rows: list[list[str]], context_above: dict | None = None, footnote: str | None = None) -> str:
    def tr(cells, tag):
        return "<tr>" + "".join(f"<{tag}>{html.escape(c)}</{tag}>" for c in cells) + "</tr>"
    head, body = (rows[:1], rows[1:]) if rows else ([], [])
    cols = max((len(r) for r in rows), default=1)
    prefix = ""
    if context_above and context_above.get("text"):
        h = context_above.get("heading")
        c = context_above.get("caption")
        parts = ([f"<strong>{html.escape(h)}</strong>"] if h else []) + ([f"<div>{html.escape(c)}</div>"] if c else [])
        prefix = f'<div class="table-context" style="margin-bottom:6px;color:#334155">{" ".join(parts) or html.escape(context_above["text"])}</div>\n'
    tfoot = f"\n<tfoot><tr><td colspan=\"{cols}\" style=\"font-size:11px;color:#475569;border-top:1px dashed #94a3b8\">{html.escape(footnote)}</td></tr></tfoot>" if footnote else ""
    return (prefix + "<table>\n<thead>\n" + "\n".join(tr(r, "th") for r in head) + "\n</thead>\n<tbody>\n"
            + "\n".join(tr(r, "td") for r in body) + "\n</tbody>" + tfoot + "\n</table>\n")


def to_md(rows: list[list[str]], context_above: dict | None = None, footnote: str | None = None) -> str:
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    esc = lambda c: c.replace("|", "\\|")
    out: list[str] = []
    if context_above and context_above.get("text"):
        if context_above.get("heading"):
            out.append(f"**{context_above['heading']}**")
        if context_above.get("caption"):
            out.append(f"> {context_above['caption']}")
        out.append("")
    out.append("| " + " | ".join(esc(c) for c in rows[0]) + " |")
    out.append("|" + "---|" * width)
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows[1:]]
    if footnote:
        out += ["", f"*Footnote:* {footnote}"]
    return "\n".join(out) + "\n"


def write_table(folder: Path, base: str, rows: list[list[str]], context_above: dict | None = None, footnote: str | None = None) -> None:
    (folder / f"{base}.csv").write_text(to_csv(rows), encoding="utf-8")
    (folder / f"{base}.html").write_text(to_html(rows, context_above=context_above, footnote=footnote), encoding="utf-8")
    (folder / f"{base}.md").write_text(to_md(rows, context_above=context_above, footnote=footnote), encoding="utf-8")


def write_layout(folder: Path, task: dict, engine: str, layout: dict) -> None:
    (folder / "layout.json").write_text(json.dumps({
        "source": task["source"], "source_pdf": str(ROOT / task["source"]), "engine": engine, "tables": layout,
    }, indent=1))


# ---------------------------------------------------------------- MinerU HTML grid
class _HtmlGrid(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.pending: dict[tuple[int, int], str] = {}
        self.cell: list[str] | None = None
        self.span = (1, 1)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self.cell, self.span = [], (int(a.get("rowspan") or 1), int(a.get("colspan") or 1))

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            text = " ".join("".join(self.cell).split())
            r = len(self.rows) - 1
            row = self.rows[r]
            while (r, len(row)) in self.pending:
                row.append(self.pending[(r, len(row))])
            c0 = len(row)
            rs, cs = self.span
            row.extend([text] * cs)
            for dr in range(1, rs):
                for dc in range(cs):
                    self.pending[(r + dr, c0 + dc)] = text
            self.cell = None


def html_to_rows(markup: str) -> list[list[str]]:
    g = _HtmlGrid()
    g.feed(markup)
    rows = [r for r in g.rows if r]
    width = max((len(r) for r in rows), default=0)
    return [r + [""] * (width - len(r)) for r in rows]


def mineru_tables(pdf: str | Path, pages: list[int]) -> list[dict]:
    import pymupdf
    spec = ",".join(str(p) for p in sorted(set(pages)))
    with tempfile.TemporaryDirectory() as tmp, pymupdf.open(pdf) as doc:
        r = subprocess.run([MINERU_KIT, "parse", str(pdf), "-p", spec, "-f", "middle_json", "-o", tmp],
                           capture_output=True, text=True, timeout=3600)
        files = list(Path(tmp).glob("*.json"))
        if r.returncode != 0 or not files:
            raise RuntimeError(f"mineru-kit failed ({r.returncode}): {(r.stderr.strip().splitlines() or ['no output'])[-1][:200]}")
        data = json.loads(files[0].read_text())
        out = []
        for pg in data["pages"]:
            page = pg["page_idx"] + 1
            if not 1 <= page <= len(doc):
                continue
            w, h = doc[page - 1].rect.width, doc[page - 1].rect.height
            for b in pg["blocks"]:
                if b.get("type") != "table":
                    continue
                body = next((c for c in b.get("content", []) if c.get("type") == "table_body"), None)
                if not body or not body.get("content"):
                    continue
                x0, y0, x1, y1 = b["bbox"]
                rows = html_to_rows(body["content"])
                if rows:
                    out.append({
                        "page": page, "bbox": [round(x0 * w, 2), round(y0 * h, 2), round(x1 * w, 2), round(y1 * h, 2)],
                        "html": body["content"], "rows": rows, "continues_prev": bool(b.get("continues_prev")),
                    })
    return out


# ---------------------------------------------------------------- engine jobs
def _wide_hlines(page) -> int:
    min_w = page.rect.width * 0.45
    n = 0
    for d in page.get_drawings():
        r = d.get("rect")
        if r and r.width >= min_w and r.height <= 4:
            n += 1
    return n


def _overlaps(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return False
    inter = (ix1 - ix0) * (iy1 - iy0)
    area_a = max((a[2] - a[0]) * (a[3] - a[1]), 1.0)
    area_b = max((b[2] - b[0]) * (b[3] - b[1]), 1.0)
    return inter / min(area_a, area_b) > 0.35


def _image_overlap_ratio(page, bbox: tuple[float, float, float, float]) -> float:
    x0, y0, x1, y1 = bbox
    area = max((x1 - x0) * (y1 - y0), 1.0)
    best = 0.0
    for img in page.get_image_info():
        ib = img.get("bbox")
        if not ib:
            continue
        ix0, iy0 = max(x0, ib[0]), max(y0, ib[1])
        ix1, iy1 = min(x1, ib[2]), min(y1, ib[3])
        if ix1 > ix0 and iy1 > iy0:
            best = max(best, ((ix1 - ix0) * (iy1 - iy0)) / area)
    return best


def _is_real_table(page, tab, strat: str, tcfg: dict) -> bool:
    """Reject 1-row shaded banners, blank checklists, and Table-of-Contents dot-leader/page-number lists."""
    x0, y0, x1, y1 = tab.bbox
    if (y1 - y0) < tcfg.get("min_height_pt", 24.0) or (x1 - x0) < tcfg.get("min_width_pt", 60.0):
        return False
    rows = clean_rows(tab.extract())
    nonempty_rows = [r for r in rows if any(c for c in r)]
    min_rows = tcfg.get("fallback_min_rows", 3) if strat == "hlines+text" else tcfg.get("min_nonempty_rows", 2)
    if len(nonempty_rows) < min_rows:
        return False
    ncols = max((len(r) for r in nonempty_rows), default=0)
    # Require >= 2 columns that EACH have >= 2 non-empty cells (rejects blank "Date" fill-in checklists)
    col_counts = [sum(1 for r in nonempty_rows if c < len(r) and r[c]) for c in range(ncols)]
    if sum(1 for cnt in col_counts if cnt >= 2) < tcfg.get("min_nonempty_cols", 2):
        return False
    col_chars = [sum(len(r[c]) for r in nonempty_rows if c < len(r)) for c in range(ncols)]
    total_chars = sum(col_chars)
    if total_chars == 0:
        return False
    # Reject Tables of Contents (dot leaders "...." or >=95% of text in 1 column with tiny page-number columns)
    dot_leader_rows = sum(1 for r in nonempty_rows if any(re.search(r"\.{4,}", c) for c in r))
    if dot_leader_rows >= max(2, len(nonempty_rows) * 0.4):
        return False
    if (max(col_chars) / total_chars) >= 0.95:
        return False
    filled_cells = [c for r in nonempty_rows for c in r if c]
    min_cells = 6 if strat == "hlines+text" else 4
    if len(filled_cells) < min_cells:
        return False
    total_cells = len(nonempty_rows) * ncols
    empty_ratio = 1.0 - (len(filled_cells) / max(total_cells, 1))
    if empty_ratio > tcfg.get("max_empty_cell_ratio", 0.65):
        return False
    return True


def _page_tables(page, cfg: dict) -> list[tuple[object, str]]:
    tcfg = cfg.get("table", {})
    primary = tcfg.get("strategy", "lines")
    found = [
        (t, primary)
        for t in page.find_tables(strategy=primary).tables
        if t.row_count and t.col_count and _is_real_table(page, t, primary, tcfg)
    ]
    if tcfg.get("fallback_horizontal_lines", False) and _wide_hlines(page) >= tcfg.get("min_horizontal_lines", 4):
        alt = page.find_tables(horizontal_strategy="lines", vertical_strategy="text").tables
        for t in alt:
            if (
                t.row_count >= 3
                and t.col_count >= 2
                and _is_real_table(page, t, "hlines+text", tcfg)
                and not any(_overlaps(t.bbox, ex.bbox) for ex, _ in found)
            ):
                found.append((t, "hlines+text"))
    found.sort(key=lambda pair: pair[0].bbox[1])
    return found


def pymupdf_job(task: dict, force: bool, layout_only: bool = False) -> dict:
    import pymupdf
    folder = OUT / "pymupdf" / task["group"] / safe(task["document_id"])
    done = folder / ("layout.json" if layout_only else "tables.json")
    if done.exists() and not force:
        return {"skipped": True}
    t0, tables, errors, layout = time.perf_counter(), [], [], {}
    folder.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(ROOT / task["source"]) as doc:
        first_size = (doc[0].rect.width, doc[0].rect.height) if len(doc) else None
        cfg = detector_config.load_config(task["group"] + "/" + task["source"], producer=doc.metadata.get("producer", ""), page_size=first_size)
        pages = task["table_pages"] if task.get("table_pages") else list(range(1, len(doc) + 1))
        for pno in pages:
            try:
                page = doc[pno - 1]
                pw, ph = round(page.rect.width, 2), round(page.rect.height, 2)
                prev_y1 = 0.0
                for n, (tab, strat) in enumerate(_page_tables(page, cfg)):
                    rows = clean_rows(tab.extract())
                    if not rows:
                        continue
                    base = f"p{pno:04d}-t{n}"
                    raw_bbox = [round(v, 2) for v in tab.bbox]
                    ctx = boxes.context_above(page, raw_bbox, pw, cfg=cfg, prev_y1=prev_y1)
                    fn = boxes.footnote(page, raw_bbox, pw, cfg=cfg)
                    fn_text = fn["text"] if fn else None
                    fn_check = boxes.check_footnote_markers(page, raw_bbox, pw, fn_text)
                    full_bbox = [raw_bbox[0], raw_bbox[1], raw_bbox[2], max(raw_bbox[3], fn["y1"])] if fn else raw_bbox
                    prev_y1 = full_bbox[3]
                    if not layout_only:
                        write_table(folder, base, rows, context_above=ctx, footnote=fn_text)
                    cols = max((len(r) for r in rows), default=0)
                    rec = {"file": base, "page": pno, "rows": len(rows), "cols": cols, "strategy": strat}
                    if ctx:
                        rec["context_above"] = ctx
                    if fn_text:
                        rec["footnote"] = fn_text
                    if fn_check["markers"]:
                        rec["footnote_check"] = fn_check
                    tables.append(rec)
                    lrec = {
                        "page": pno, "bbox": full_bbox, "table_bottom": raw_bbox[3],
                        "page_w": pw, "page_h": ph, "rows": len(rows), "cols": cols, "strategy": strat,
                    }
                    if ctx:
                        lrec["context_above"] = ctx
                    if fn:
                        lrec["footnote"] = fn_text
                        lrec["footnote_bbox"] = fn["bbox"]
                    if fn_check["markers"]:
                        lrec["footnote_check"] = fn_check
                    layout[base] = lrec
            except Exception as e:  # noqa: BLE001
                errors.append({"page": pno, "error": f"{type(e).__name__}: {str(e)[:150]}"})
    write_layout(folder, task, "pymupdf", layout)
    if not layout_only:
        (folder / "tables.json").write_text(json.dumps({
            "source": task["source"], "engine": "pymupdf", "family": cfg.get("family"),
            "tables": tables, "errors": errors, "seconds": round(time.perf_counter() - t0, 2),
        }, indent=1))
    return {"tables": len(tables), "errors": len(errors)}


_CONV = None


def docling_job(task: dict, force: bool, layout_only: bool = False) -> dict:
    global _CONV
    folder = OUT / "docling" / task["group"] / safe(task["document_id"])
    done = folder / ("layout.json" if layout_only else "tables.json")
    if done.exists() and not force:
        return {"skipped": True}
    if _CONV is None:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
        opts = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
        _CONV = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    t0, tables, errors, layout = time.perf_counter(), [], [], {}
    folder.mkdir(parents=True, exist_ok=True)
    lo, hi = min(task["table_pages"]), max(task["table_pages"])
    try:
        res = _CONV.convert(str(ROOT / task["source"]), page_range=(lo, hi))
        doc = res.document
        seen: dict[int, int] = {}
        for tab in doc.tables:
            page = tab.prov[0].page_no if tab.prov else 0
            n = seen[page] = seen.get(page, -1) + 1
            base = f"p{page:04d}-t{n}"
            df = tab.export_to_dataframe(doc)
            rows = clean_rows([list(map(str, df.columns))] + df.values.tolist())
            if not layout_only:
                (folder / f"{base}.csv").write_text(df.to_csv(index=False), encoding="utf-8")
                (folder / f"{base}.html").write_text(tab.export_to_html(doc), encoding="utf-8")
                (folder / f"{base}.md").write_text(tab.export_to_markdown(doc) + "\n", encoding="utf-8")
            tables.append({"file": base, "page": page, "rows": len(rows), "cols": df.shape[1]})
            if tab.prov:
                ph = doc.pages[page].size.height
                b = tab.prov[0].bbox.to_top_left_origin(ph)
                layout[base] = {
                    "page": page, "bbox": [round(v, 2) for v in (b.l, b.t, b.r, b.b)],
                    "page_w": round(doc.pages[page].size.width, 2), "page_h": round(ph, 2),
                    "rows": len(rows), "cols": int(df.shape[1]),
                }
    except Exception as e:  # noqa: BLE001
        errors.append({"error": f"{type(e).__name__}: {str(e)[:200]}"})
    write_layout(folder, task, "docling", layout)
    if not layout_only:
        (folder / "tables.json").write_text(json.dumps({
            "source": task["source"], "engine": "docling", "page_range": [lo, hi],
            "tables": tables, "errors": errors, "seconds": round(time.perf_counter() - t0, 2),
        }, indent=1))
    return {"tables": len(tables), "errors": len(errors)}


def mineru_job(task: dict, force: bool, layout_only: bool = False) -> dict:
    import pymupdf
    folder = OUT / "mineru" / task["group"] / safe(task["document_id"])
    if (folder / "tables.json").exists() and not force:
        return {"skipped": True}
    t0, tables, errors, layout = time.perf_counter(), [], [], {}
    folder.mkdir(parents=True, exist_ok=True)
    pages = sorted(set(task["table_pages"]))
    try:
        seen: dict[int, int] = {}
        with pymupdf.open(ROOT / task["source"]) as doc:
            for t in mineru_tables(ROOT / task["source"], pages):
                n = seen[t["page"]] = seen.get(t["page"], -1) + 1
                base = f"p{t['page']:04d}-t{n}"
                rows = clean_rows(t["rows"])
                (folder / f"{base}.csv").write_text(to_csv(rows), encoding="utf-8")
                (folder / f"{base}.html").write_text(t["html"], encoding="utf-8")
                (folder / f"{base}.md").write_text(to_md(rows), encoding="utf-8")
                cols = max((len(r) for r in rows), default=0)
                tables.append({"file": base, "page": t["page"], "rows": len(rows), "cols": cols, "continues_prev": t["continues_prev"]})
                pw, ph = doc[t["page"] - 1].rect.width, doc[t["page"] - 1].rect.height
                layout[base] = {"page": t["page"], "bbox": t["bbox"], "page_w": round(pw, 2), "page_h": round(ph, 2), "rows": len(rows), "cols": cols}
    except Exception as e:  # noqa: BLE001
        errors.append({"error": f"{type(e).__name__}: {str(e)[:200]}"})
    write_layout(folder, task, "mineru", layout)
    (folder / "tables.json").write_text(json.dumps({
        "source": task["source"], "engine": "mineru", "pages": pages,
        "tables": tables, "errors": errors, "seconds": round(time.perf_counter() - t0, 2),
    }, indent=1))
    return {"tables": len(tables), "errors": len(errors)}


def run(engine: str, rows: list[dict], workers: int, force: bool, layout_only: bool = False) -> None:
    job = {"pymupdf": pymupdf_job, "docling": docling_job, "mineru": mineru_job}[engine]
    t0, n_done, n_tab, n_err, n_skip = time.time(), 0, 0, 0, 0
    with ProcessPoolExecutor(workers) as pool:
        futs = {pool.submit(job, t, force, layout_only): t for t in rows}
        for f in as_completed(futs):
            t = futs[f]
            try:
                r = f.result()
            except Exception as e:  # noqa: BLE001
                r = {"tables": 0, "errors": 1}
                print(f"FAIL {t['group']}/{t['document_id']}: {type(e).__name__}: {str(e)[:150]}", flush=True)
            n_done += 1
            n_skip += bool(r.get("skipped"))
            n_tab += r.get("tables", 0)
            n_err += r.get("errors", 0)
            if n_done % 10 == 0 or n_done == len(rows):
                print(f"[{engine}] {n_done}/{len(rows)} pdfs, {n_tab} tables, {n_err} errors, {n_skip} skipped, {time.time() - t0:.0f}s", flush=True)


def _task_for_pdf(pdf_arg: str) -> dict:
    rel = pdf_arg[pdf_arg.find("pdfs/"):] if "pdfs/" in pdf_arg else pdf_arg
    if SCAN.exists():
        for r in json.loads(SCAN.read_text()):
            if r.get("source") == rel:
                return {**r, "table_pages": None}  # scan all pages so horizontal-lines-only pages are caught too
    group = "group-02-forms-single-column-text"
    for gdir in sorted(ROOT.glob("group-*")):
        fl = gdir / "files.txt"
        if fl.exists() and rel in fl.read_text():
            group = gdir.name
            break
    return {"group": group, "document_id": Path(rel).stem, "source": rel, "table_pages": None}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=["pymupdf", "docling", "mineru", "both"], default="both")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--groups", default="01,02,03,04,05")
    ap.add_argument("--pdf", help="Re-extract a single PDF (scans all pages with detector_config + footnote/context pass)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--layout-only", action="store_true")
    ap.add_argument("--no-postprocess", action="store_true")
    a = ap.parse_args()
    rows = [_task_for_pdf(a.pdf)] if a.pdf else tasks(a.limit, tuple(f"group-{g.strip()}" for g in a.groups.split(",")))
    print(f"{len(rows)} PDFs with tables")
    for eng in (["pymupdf", "docling"] if a.engine == "both" else [a.engine]):
        run(eng, rows, a.workers, a.force or bool(a.pdf), a.layout_only)
    if not a.layout_only and not a.no_postprocess:
        import merge
        merge.postprocess(a.engine, a.limit)


if __name__ == "__main__":
    main()
