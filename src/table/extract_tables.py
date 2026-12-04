#!/usr/bin/env python3
"""Extract every table of the PDFs that have tables in groups 1-5 as CSV, HTML and Markdown, with PyMuPDF and Docling.

PDFs come from pymupdf-table-scan/pdfs-with-tables.json (PDFs where PyMuPDF found a table), so "has a table" means
"PyMuPDF found one". Output, one folder per engine:

    table-extraction/pymupdf/<group>/<pdf-stem>/p<page>-t<n>.{csv,html,md}   (+ tables.json)
    table-extraction/docling/<group>/<pdf-stem>/p<page>-t<n>.{csv,html,md}   (+ tables.json)

PyMuPDF reads page.find_tables(strategy="lines") on the pages the scan flagged. Docling converts the PDF (no OCR; these
are text PDFs) over the page range that covers those pages and exports each table it finds, so Docling may find
tables PyMuPDF missed and vice versa. Resumable: a PDF whose tables.json exists is skipped (use --force to redo).

After extraction a post-processing step (merge_tables.py) joins tables that continue across a page break, into merged/ in
each PDF folder, and writes table-extraction/index.csv with every PDF's path (skip it with --no-postprocess). Docling and
PyMuPDF have no cross-page table joining of their own, so that step is our own Python code.

Each PDF folder also gets layout.json: the PDF's path plus, per table file, its bounding box (points, origin top-left)
and the page size. merge_tables.py needs it to join tables that continue across a page break. `--layout-only` writes
just layout.json (no csv/html/md/tables.json), for folders extracted before layout.json existed.
Run with bin/py (united/.venv-united, which has pymupdf and docling):

    bin/py src/table/extract_tables.py --engine pymupdf --workers 8
    bin/py src/table/extract_tables.py --engine docling --workers 2 --limit 3
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCAN = ROOT / "pymupdf-table-scan" / "pdfs-with-tables.json"
OUT = ROOT / "table-extraction"
GROUPS = ("group-01", "group-02", "group-03", "group-04", "group-05")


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


def to_html(rows: list[list[str]]) -> str:
    def tr(cells, tag):
        return "<tr>" + "".join(f"<{tag}>{html.escape(c)}</{tag}>" for c in cells) + "</tr>"
    head, body = (rows[:1], rows[1:]) if rows else ([], [])
    return ("<table>\n<thead>\n" + "\n".join(tr(r, "th") for r in head) + "\n</thead>\n<tbody>\n"
            + "\n".join(tr(r, "td") for r in body) + "\n</tbody>\n</table>\n")


def to_md(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    esc = lambda c: c.replace("|", "\\|")
    lines = ["| " + " | ".join(esc(c) for c in rows[0]) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows[1:]]
    return "\n".join(lines) + "\n"


def write_table(folder: Path, base: str, rows: list[list[str]]) -> None:
    (folder / f"{base}.csv").write_text(to_csv(rows), encoding="utf-8")
    (folder / f"{base}.html").write_text(to_html(rows), encoding="utf-8")
    (folder / f"{base}.md").write_text(to_md(rows), encoding="utf-8")


def write_layout(folder: Path, task: dict, engine: str, layout: dict) -> None:
    (folder / "layout.json").write_text(json.dumps({
        "source": task["source"], "source_pdf": str(ROOT / task["source"]), "engine": engine, "tables": layout}, indent=1))


def pymupdf_job(task: dict, force: bool, layout_only: bool = False) -> dict:
    import pymupdf
    folder = OUT / "pymupdf" / task["group"] / safe(task["document_id"])
    done = folder / ("layout.json" if layout_only else "tables.json")
    if done.exists() and not force:
        return {"skipped": True}
    t0, tables, errors, layout = time.perf_counter(), [], [], {}
    folder.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(ROOT / task["source"]) as doc:
        for pno in task["table_pages"]:
            try:
                page = doc[pno - 1]
                for n, tab in enumerate(page.find_tables(strategy="lines").tables):
                    rows = clean_rows(tab.extract())
                    base = f"p{pno:04d}-t{n}"
                    if not layout_only:
                        write_table(folder, base, rows)
                    cols = max((len(r) for r in rows), default=0)
                    tables.append({"file": base, "page": pno, "rows": len(rows), "cols": cols})
                    layout[base] = {"page": pno, "bbox": [round(v, 2) for v in tab.bbox], "page_w": round(page.rect.width, 2),
                                    "page_h": round(page.rect.height, 2), "rows": len(rows), "cols": cols}
            except Exception as e:  # noqa: BLE001
                errors.append({"page": pno, "error": f"{type(e).__name__}: {str(e)[:150]}"})
    write_layout(folder, task, "pymupdf", layout)
    if not layout_only:
        (folder / "tables.json").write_text(json.dumps({"source": task["source"], "engine": "pymupdf", "tables": tables,
                                                        "errors": errors, "seconds": round(time.perf_counter() - t0, 2)}, indent=1))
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
                layout[base] = {"page": page, "bbox": [round(v, 2) for v in (b.l, b.t, b.r, b.b)], "page_w": round(doc.pages[page].size.width, 2),
                                "page_h": round(ph, 2), "rows": len(rows), "cols": int(df.shape[1])}
    except Exception as e:  # noqa: BLE001
        errors.append({"error": f"{type(e).__name__}: {str(e)[:200]}"})
    write_layout(folder, task, "docling", layout)
    if not layout_only:
        (folder / "tables.json").write_text(json.dumps({"source": task["source"], "engine": "docling", "page_range": [lo, hi],
                                                        "tables": tables, "errors": errors,
                                                        "seconds": round(time.perf_counter() - t0, 2)}, indent=1))
    return {"tables": len(tables), "errors": len(errors)}


def mineru_job(task: dict, force: bool, layout_only: bool = False) -> dict:
    """MinerU on the pages that have tables (slow: ~10-15 s per page). Writes the same files as the other engines; the .html is
    MinerU's own (merged cells kept)."""
    import mineru_engine
    folder = OUT / "mineru" / task["group"] / safe(task["document_id"])
    if (folder / "tables.json").exists() and not force:
        return {"skipped": True}
    t0, tables, errors, layout = time.perf_counter(), [], [], {}
    folder.mkdir(parents=True, exist_ok=True)
    pages = sorted(set(task["table_pages"]))
    try:
        seen: dict[int, int] = {}
        for t in mineru_engine.mineru_tables(ROOT / task["source"], pages):
            n = seen[t["page"]] = seen.get(t["page"], -1) + 1
            base = f"p{t['page']:04d}-t{n}"
            rows = clean_rows(t["rows"])
            (folder / f"{base}.csv").write_text(to_csv(rows), encoding="utf-8")
            (folder / f"{base}.html").write_text(t["html"], encoding="utf-8")
            (folder / f"{base}.md").write_text(to_md(rows), encoding="utf-8")
            cols = max((len(r) for r in rows), default=0)
            tables.append({"file": base, "page": t["page"], "rows": len(rows), "cols": cols, "continues_prev": t["continues_prev"]})
            import pymupdf
            with pymupdf.open(ROOT / task["source"]) as d:
                pw, ph = d[t["page"] - 1].rect.width, d[t["page"] - 1].rect.height
            layout[base] = {"page": t["page"], "bbox": t["bbox"], "page_w": round(pw, 2), "page_h": round(ph, 2), "rows": len(rows), "cols": cols}
    except Exception as e:  # noqa: BLE001
        errors.append({"error": f"{type(e).__name__}: {str(e)[:200]}"})
    write_layout(folder, task, "mineru", layout)
    (folder / "tables.json").write_text(json.dumps({"source": task["source"], "engine": "mineru", "pages": pages, "tables": tables,
                                                    "errors": errors, "seconds": round(time.perf_counter() - t0, 2)}, indent=1))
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
                print(f"[{engine}] {n_done}/{len(rows)} pdfs, {n_tab} tables, {n_err} errors, {n_skip} skipped, "
                      f"{time.time() - t0:.0f}s", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=["pymupdf", "docling", "mineru", "both"], default="both")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, help="only the first N PDFs (sorted by group, name)")
    ap.add_argument("--groups", default="01,02,03,04,05", help="comma list of group numbers")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--layout-only", action="store_true", help="only write layout.json (bbox + page size) per PDF")
    ap.add_argument("--no-postprocess", action="store_true", help="skip the join-across-pages step (merge_tables.py) after extraction")
    a = ap.parse_args()
    rows = tasks(a.limit, tuple(f"group-{g.strip()}" for g in a.groups.split(",")))
    print(f"{len(rows)} PDFs with tables")
    for eng in (["pymupdf", "docling"] if a.engine == "both" else [a.engine]):
        run(eng, rows, a.workers, a.force, a.layout_only)
    if not a.layout_only and not a.no_postprocess:
        # Post-processing: neither Docling nor PyMuPDF joins a table that continues on the next page, so merge_tables.py does
        import merge_tables
        merge_tables.postprocess(a.engine, a.limit)  # "both" = pymupdf + docling; mineru only when asked for


if __name__ == "__main__":
    main()
