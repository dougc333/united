"""Per-page packages for PDFs that have tables, written next to the original PDF.

    <pdf folder>/<pdf name>/manifest.json            run-manifest style: provenance, workflow job, extractors
    <pdf folder>/<pdf name>/qc-report.json           qc-report style: both-engine agreement, errors, gate
    <pdf folder>/<pdf name>/pages/page-001/          one folder per table page:
        source.pdf   page.png   page.md (Docling)   page-manifest.json
    table-extraction/pdfs-with-tables.json           index of every package

Scopes (which pages get a package):
    docling      pages where Docling found a table
    all          pages where either engine found a table
    all-md-docling   like all, but page.md is only produced where Docling found a table

    DOCLING_SERVE_URL=http://127.0.0.1:5001 bin/py src/table/build_table_pages.py --scope docling [--pdf SUBSTR] [--dest-root DIR] [--limit N]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import both_score  # noqa: E402
import extract  # noqa: E402

OUT = ROOT / "table-extraction"
INDEX = OUT / "pdfs-with-tables.json"
ENGINES = ("pymupdf", "docling")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        return {}


def table_pages(task: dict) -> tuple[dict[int, dict[str, list[dict]]], dict]:
    """{page: {engine: [table box...]}} plus each engine's tables.json."""
    pages: dict[int, dict[str, list[dict]]] = {}
    meta = {}
    for e in ENGINES:
        d = OUT / e / task["group"] / extract.safe(task["document_id"])
        meta[e] = read(d / "tables.json")
        for tid, t in (read(d / "layout.json").get("tables") or {}).items():
            pages.setdefault(t["page"], {}).setdefault(e, []).append(
                {"id": tid, "bbox": t["bbox"], "rows": t.get("rows"), "cols": t.get("cols")})
    return pages, meta


def wanted(pages: dict, scope: str) -> list[int]:
    return sorted(p for p, by in pages.items() if scope != "docling" or by.get("docling"))


def build_page(src: Path, page: int, dest: Path, scale: float, want_md: bool, serve: str) -> dict:
    import pymupdf
    dest.mkdir(parents=True, exist_ok=True)
    one = dest / "source.pdf"
    with pymupdf.open(src) as d:
        n = pymupdf.open()
        n.insert_pdf(d, from_page=page - 1, to_page=page - 1)
        n.save(one, garbage=3, deflate=True)
        pg = d[page - 1]
        (dest / "page.png").write_bytes(pg.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png"))
        w, h = pg.rect.width, pg.rect.height
    md_status, secs = "skipped", None
    if want_md and serve:
        try:
            doc, ps = extract._convert_via_server(serve, one, 1, 1)
            (dest / "page.md").write_text(doc.export_to_markdown(), encoding="utf-8")
            md_status, secs = "passed", sum(ps.values()) if ps else None
        except Exception as e:  # noqa: BLE001
            md_status = f"failed: {str(e)[:160]}"
    return {"page_width_pt": round(w, 2), "page_height_pt": round(h, 2), "png_scale": scale, "png_dpi": round(72 * scale),
            "markdown_status": md_status, "markdown_seconds": secs, "single_page_pdf_sha256": sha256(one)}


def build_pdf(task: dict, scope: str, scale: float, serve: str, dest_root: Path | None, scores: dict) -> dict | None:
    src = ROOT / task["source"]
    pages, meta = table_pages(task)
    todo = wanted(pages, scope)
    if not todo or not src.is_file():
        return None
    stem = src.stem
    base = (dest_root / Path(task["source"]).parent if dest_root else src.parent) / stem
    width = max(3, len(str(max(todo))))
    src_sha = sha256(src)
    score = scores.get(both_score.row_key(task["group"], task["document_id"]), {})
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    run_id = score.get("run_id") or "unknown"
    ext = {e: (meta[e].get("extractor") or {}) | {"seconds": meta[e].get("seconds"), "pages_processed": meta[e].get("pages_processed"),
                                                  "errors": meta[e].get("errors") or []} for e in ENGINES}
    entries = []
    for p in todo:
        d = base / "pages" / f"page-{p:0{width}d}"
        by = pages[p]
        want_md = scope != "all-md-docling" or bool(by.get("docling"))
        info = build_page(src, p, d, scale, want_md, serve)
        pm = {"page": p, "source_pdf": f"pages/{d.name}/source.pdf", "source_sha256": info.pop("single_page_pdf_sha256"),
              "original_pdf": task["source"], "original_sha256": src_sha, "original_page": p,
              "png": "page.png", "markdown": "page.md" if info["markdown_status"] == "passed" else None,
              "tool_id": "docling-serve" if serve else "none",
              "found_by": [e for e in ENGINES if by.get(e)],
              "tables": {e: by.get(e, []) for e in ENGINES},
              "workflow_job": run_id, **info}
        (d / "page-manifest.json").write_text(json.dumps(pm, indent=1))
        entries.append({"page": p, "dir": f"pages/{d.name}", "found_by": pm["found_by"], "markdown_status": info["markdown_status"],
                        "tables": {e: len(by.get(e, [])) for e in ENGINES}})
    all_pages = {e: sorted({p for p, by in pages.items() if by.get(e)}) for e in ENGINES}
    manifest = {
        "schema_version": 1, "run_id": run_id, "created_at": now, "family": task["group"], "document_id": task["document_id"],
        "source": task["source"], "source_abs": str(src), "source_sha256": src_sha, "source_bytes": src.stat().st_size,
        "page_count": score.get("pages") or ext["docling"].get("pages_processed") or ext["pymupdf"].get("pages_processed"),
        "pipeline": "table-pages-package", "scope": scope, "workflow": {"type": "BothScoreWorkflow", "id": run_id, "task_queue": "united-tables"},
        "extractors": ext, "table_pages": todo, "table_pages_by_engine": all_pages, "pages": entries,
        "png_scale": scale, "page_markdown_engine": "docling" if serve else None, "data_classification": "public", "promotion_status": "not_promoted"}
    qc = {
        "status": "needs_visual_review" if score.get("needs_attention") else "ok", "source_sha256": src_sha,
        "page_count": manifest["page_count"], "table_page_count": len(todo),
        "table_count": {e: len(meta[e].get("tables") or []) for e in ENGINES},
        "agreement": {k: score.get(k) for k in ("agreement", "matched", "pymupdf_only", "docling_only", "mean_iou", "needs_attention")},
        "review_gate": {k: score.get(k) for k in ("gate", "gate_note", "gate_at")},
        "structural_errors": [x for e in ENGINES for x in (meta[e].get("errors") or [])],
        "markdown_failures": [x["page"] for x in entries if str(x["markdown_status"]).startswith("failed")]}
    base.mkdir(parents=True, exist_ok=True)
    (base / "manifest.json").write_text(json.dumps(manifest, indent=1))
    (base / "qc-report.json").write_text(json.dumps(qc, indent=1))
    return {"key": both_score.row_key(task["group"], task["document_id"]), "group": task["group"], "source": task["source"],
            "package": str(base.relative_to(dest_root) if dest_root else base.relative_to(ROOT)), "table_pages": todo, "run_id": run_id,
            "found_by": {e: all_pages[e] for e in ENGINES}, "source_sha256": src_sha}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", choices=["docling", "all", "all-md-docling"], default="docling")
    ap.add_argument("--pdf", help="only PDFs whose source path contains this text")
    ap.add_argument("--dest-root", type=Path, help="write under this folder (mirroring the pdfs/ layout) instead of next to the PDFs")
    ap.add_argument("--scale", type=float, default=3.0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--index", type=Path, default=INDEX)
    a = ap.parse_args()
    serve = extract.docling_serve_url()
    if not serve and a.scope != "all":
        print("warning: DOCLING_SERVE_URL not set, page.md will be skipped", file=sys.stderr)
    scores = both_score.read_scores()
    rows, done = [], 0
    for t in extract._tasks_from_group_dirs(None, None):
        if a.pdf and a.pdf not in t["source"]:
            continue
        r = build_pdf(t, a.scope, a.scale, serve, a.dest_root, scores)
        if r:
            rows.append(r)
            done += 1
            print(done, r["package"], len(r["table_pages"]), "pages", flush=True)
            if a.limit and done >= a.limit:
                break
    a.index.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "scope": a.scope,
                                   "pdf_count": len(rows), "page_count": sum(len(r["table_pages"]) for r in rows), "pdfs": rows}, indent=1))
    print("index", a.index, len(rows), "pdfs")


if __name__ == "__main__":
    main()
