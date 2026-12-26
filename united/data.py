"""Disk & SQLite loaders for `united/show.py` and Temporal activities.

All PyMuPDF, SQLite (`rsi/data/corpus.db`), and `table-extraction/docling/` file access
lives here so `united/pipelines/*.py` remain 100% pure and stateless.
"""
from __future__ import annotations

from html.parser import HTMLParser
import json
from pathlib import Path
import sqlite3

import pymupdf

from united.tokenizer import content_hash
from united.types import ChunkRecord, DoclingTable, PageData, PageFeatures, WordBox

REPO_ROOT = Path(__file__).resolve().parent.parent
CORPUS_DB = REPO_ROOT / "rsi" / "data" / "corpus.db"
DOCLING_DIR = REPO_ROOT / "table-extraction" / "docling"


class _PlainTableText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        s = data.strip()
        if s:
            self.parts.append(s)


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

    pdata = load_page_data(rel_path, page_num)
    return PageFeatures(
        rel_path=rel_path,
        page_num=page_num,
        kind="text" if len(pdata["words"]) >= 15 else "image_only",
        width=pdata["width"],
        height=pdata["height"],
        word_count=len(pdata["words"]),
    )


def load_all_page_features(rel_path: str) -> list[PageFeatures]:
    """Load Stage 1 geometry features for every page of `rel_path` in page order."""
    if CORPUS_DB.is_file():
        con = sqlite3.connect(f"file:{CORPUS_DB}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            rows = con.execute(
                """
                SELECT d.rel_path, o.page_num, o.kind,
                       c.width, c.height, c.rotation, c.word_count, c.num_count, c.widget_count,
                       c.img_count, c.img_ratio, c.geha_img_count, c.cdrawings, c.is_vector_bomb,
                       c.n_rect, c.n_hlines, c.n_curve, c.n_fills, c.draw_frac,
                       c.aligned_table_rows, c.col_peaks, c.form_cue, c.caption_cue
                FROM documents d
                JOIN page_occurrences o ON o.doc_id = d.doc_id
                LEFT JOIN canonical_pages c ON c.dedup_key = o.dedup_key
                WHERE d.rel_path = ?
                ORDER BY o.page_num
                """,
                (rel_path,),
            ).fetchall()
            if rows:
                return [PageFeatures(**{k: r[k] for k in r.keys() if r[k] is not None}) for r in rows]
        finally:
            con.close()

    full = REPO_ROOT / rel_path
    with pymupdf.open(str(full)) as doc:
        n_pages = len(doc)
    return [load_page_features(rel_path, p) for p in range(1, n_pages + 1)]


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


def crop_page_region(
    rel_path: str,
    page_num: int,
    bbox: tuple[float, float, float, float] | None = None,
    *,
    dpi: int = 180,
) -> tuple[bytes, list[str]]:
    """Render a cropped chart region PNG + extract annotated numeric/percentage tokens inside that bbox."""
    full = REPO_ROOT / rel_path
    with pymupdf.open(str(full)) as doc:
        page = doc[page_num - 1]
        clip = pymupdf.Rect(*bbox) if bbox is not None else page.rect
        png_bytes = page.get_pixmap(dpi=dpi, clip=clip, alpha=False).tobytes("png")
        tokens: list[str] = []
        for w in page.get_text("words", clip=clip):
            tok = str(w[4]).strip(" ,.;:()[]")
            if tok and any(ch.isdigit() for ch in tok) and tok not in tokens:
                tokens.append(tok)
        return png_bytes, tokens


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


def load_precomputed_table_chunks(limit_runs: int = 400) -> list[ChunkRecord]:
    """Load precomputed Docling tables across the corpus as `ChunkRecord`s for BM25 indexing ($0)."""
    if not DOCLING_DIR.is_dir():
        return []
    chunks: list[ChunkRecord] = []
    run_dirs = sorted(p.parent for p in DOCLING_DIR.glob("*/*/tables.json"))
    if limit_runs > 0:
        run_dirs = run_dirs[:limit_runs]

    for rdir in run_dirs:
        try:
            tmeta = json.loads((rdir / "tables.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        source = str(tmeta.get("source") or rdir.name)
        for hf in sorted(rdir.glob("p*-t*.html")):
            raw_html = hf.read_text(encoding="utf-8", errors="replace")
            parser = _PlainTableText()
            parser.feed(raw_html)
            txt = " ".join(parser.parts)
            if not txt:
                continue
            pnum = 1
            if hf.stem.startswith("p") and "-t" in hf.stem:
                try:
                    pnum = int(hf.stem[1 : hf.stem.index("-t")])
                except ValueError:
                    pnum = 1
            chunks.append(
                {
                    "chunk_hash": content_hash(txt, prefix="t:"),
                    "kind": "table",
                    "text": txt,
                    "html": raw_html,
                    "doc_ids": [source],
                    "page_num": pnum,
                }
            )
    return chunks
