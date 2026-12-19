"""Disk & SQLite loaders for `united/show.py` and Temporal activities.

All PyMuPDF, SQLite (`rsi/data/corpus.db`), and `table-extraction/docling/` file access
lives here so `united/pipelines/*.py` remain 100% pure and stateless.
"""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3

import pymupdf

from united.types import DoclingTable, PageData, PageFeatures, WordBox

REPO_ROOT = Path(__file__).resolve().parent.parent
CORPUS_DB = REPO_ROOT / "rsi" / "data" / "corpus.db"
DOCLING_DIR = REPO_ROOT / "table-extraction" / "docling"


def resolve_rel_path(pdf_arg: str) -> str:
    """Accept `pdfs/...`, absolute path, or unique PDF stem/basename from corpus.db."""
    p = Path(pdf_arg)
    if p.is_absolute() and p.is_file():
        return str(p.relative_to(REPO_ROOT))
    if (REPO_ROOT / pdf_arg).is_file():
        return pdf_arg
    if CORPUS_DB.is_file():
        con = sqlite3.connect(f"file:{CORPUS_DB}?mode=ro", uri=True)
        try:
            row = con.execute(
                "SELECT rel_path FROM documents WHERE rel_path LIKE ? ORDER BY is_canonical_doc DESC, rel_path LIMIT 1",
                (f"%{pdf_arg}%",),
            ).fetchone()
            if row:
                return str(row[0])
        finally:
            con.close()
    raise FileNotFoundError(f"Could not resolve PDF {pdf_arg!r}")


def load_page_features(rel_path: str, page_num: int) -> PageFeatures:
    """Lookup precomputed Stage 1 features in `corpus.db` (follows dedup_key pointer if duplicate page)."""
    if CORPUS_DB.is_file():
        con = sqlite3.connect(f"file:{CORPUS_DB}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            row = con.execute(
                """
                SELECT d.rel_path, o.page_num, o.kind,
                       c.width, c.height, c.rotation, c.word_count, c.num_count, c.widget_count,
                       c.img_count, c.img_ratio, c.geha_img_count, c.cdrawings, c.is_vector_bomb,
                       c.n_rect, c.n_hlines, c.n_curve, c.n_fills, c.draw_frac,
                       c.aligned_table_rows, c.col_peaks, c.form_cue, c.caption_cue
                FROM documents d
                JOIN page_occurrences o ON o.doc_id = d.doc_id AND o.page_num = ?
                LEFT JOIN canonical_pages c ON c.dedup_key = o.dedup_key
                WHERE d.rel_path = ?
                """,
                (page_num, rel_path),
            ).fetchone()
            if row is not None:
                return PageFeatures(**{k: row[k] for k in row.keys() if row[k] is not None})
        finally:
            con.close()

    # Fallback: measure directly from PDF if not in corpus.db
    pdata = load_page_data(rel_path, page_num)
    return PageFeatures(
        rel_path=rel_path,
        page_num=page_num,
        kind="text" if len(pdata["words"]) >= 15 else "image_only",
        width=pdata["width"],
        height=pdata["height"],
        word_count=len(pdata["words"]),
    )


def load_page_data(rel_path: str, page_num: int, *, render_dpi: int = 0) -> PageData:
    """Open `rel_path` at 1-based `page_num` and extract rotation-corrected word boxes (+ optional PNG)."""
    full = REPO_ROOT / rel_path
    with pymupdf.open(str(full)) as doc:
        page = doc[page_num - 1]
        rect = page.rect
        rot = int(page.rotation) % 360
        mat = page.rotation_matrix
        words: list[WordBox] = []
        for w in page.get_text("words"):
            if rot != 0:
                r = pymupdf.Rect(w[0], w[1], w[2], w[3]) * mat
                words.append({"x0": round(r.x0, 2), "y0": round(r.y0, 2), "x1": round(r.x1, 2), "y1": round(r.y1, 2), "text": w[4]})
            else:
                words.append({"x0": round(w[0], 2), "y0": round(w[1], 2), "x1": round(w[2], 2), "y1": round(w[3], 2), "text": w[4]})
        png_bytes = page.get_pixmap(dpi=render_dpi, alpha=False).tobytes("png") if render_dpi > 0 else None
        return {
            "doc_id": rel_path,
            "rel_path": rel_path,
            "page_num": page_num,
            "width": round(float(rect.width), 2),
            "height": round(float(rect.height), 2),
            "words": words,
            "png_bytes": png_bytes,
        }


def load_precomputed_docling_tables(page: PageData) -> list[DoclingTable]:
    """Load precomputed `table-extraction/docling/*/*/` tables for `(rel_path, page_num)` ($0)."""
    rel_path = page.get("rel_path", "")
    page_num = int(page.get("page_num") or 1)
    if not rel_path or not DOCLING_DIR.is_dir():
        return []

    run_dir: Path | None = None
    if CORPUS_DB.is_file():
        con = sqlite3.connect(f"file:{CORPUS_DB}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT run_dir FROM docling_runs WHERE rel_path = ?", (rel_path,)).fetchone()
            if row:
                cand = REPO_ROOT / str(row[0])
                if cand.is_dir():
                    run_dir = cand
        finally:
            con.close()

    if run_dir is None:
        stem = Path(rel_path).stem
        for tj in DOCLING_DIR.glob(f"*/{stem}*/tables.json"):
            try:
                if json.loads(tj.read_text(encoding="utf-8")).get("source") == rel_path:
                    run_dir = tj.parent
                    break
            except Exception:
                pass

    if run_dir is None or not (run_dir / "layout.json").is_file():
        return []

    layout = json.loads((run_dir / "layout.json").read_text(encoding="utf-8")).get("tables") or {}
    out: list[DoclingTable] = []
    prefix = f"p{page_num:04d}-t"
    for html_file in sorted(run_dir.glob(f"{prefix}*.html")):
        tid = html_file.stem
        meta = layout.get(tid) or {}
        ctx = meta.get("context_above") or {}
        out.append(
            {
                "table_id": tid,
                "bbox": list(meta.get("bbox") or []),
                "html": html_file.read_text(encoding="utf-8"),
                "heading": str(ctx.get("heading") or ""),
                "caption": str(ctx.get("caption") or ""),
            }
        )
    return out
