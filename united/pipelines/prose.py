"""Category 2: Column-aware PyMuPDF prose chunker with reflow-safe chunk_hash ($0)."""
from __future__ import annotations

import html

from united.tokenizer import content_hash
from united.types import ChunkRecord, PageData, WordBox


def _reading_order_text(words: list[WordBox], width: float, height: float) -> str:
    if not words:
        return ""
    y_lo, y_hi = height * 0.08, height * 0.92
    body = [w for w in words if y_lo <= 0.5 * (w["y0"] + w["y1"]) <= y_hi] or list(words)

    mid = width * 0.50
    crossing = [w for w in body if w["x0"] < mid - 10.0 and w["x1"] > mid + 10.0]
    left = [w for w in body if w["x1"] <= mid + 10.0]
    right = [w for w in body if w["x0"] >= mid - 10.0]

    # Only treat as 2-column when both halves have dense text and few lines cross the gutter
    columns = [left, right] if (len(left) >= 20 and len(right) >= 20 and len(crossing) <= 3) else [body]

    paragraphs: list[str] = []
    for col in columns:
        col_sorted = sorted(col, key=lambda w: (round(w["y0"] / 3.5), w["x0"]))
        lines: list[tuple[float, str]] = []
        cur_y = -999.0
        cur_words: list[WordBox] = []
        for w in col_sorted:
            if abs(w["y0"] - cur_y) > 3.5:
                if cur_words:
                    cur_words.sort(key=lambda x: x["x0"])
                    lines.append((cur_y, " ".join(x["text"] for x in cur_words)))
                cur_words = [w]
                cur_y = w["y0"]
            else:
                cur_words.append(w)
        if cur_words:
            cur_words.sort(key=lambda x: x["x0"])
            lines.append((cur_y, " ".join(x["text"] for x in cur_words)))

        buf: list[str] = []
        prev_y = None
        for y0, ln in lines:
            if prev_y is not None and (y0 - prev_y) > 18.0 and buf:
                paragraphs.append(" ".join(buf))
                buf = []
            buf.append(ln)
            prev_y = y0
        if buf:
            paragraphs.append(" ".join(buf))
    return "\n\n".join(p.strip() for p in paragraphs if p.strip())


def extract_prose(page: PageData, max_words: int = 260) -> list[ChunkRecord]:
    """Extract reading-order prose chunks with reflow-safe `chunk_hash`."""
    full_text = _reading_order_text(
        page.get("words") or [],
        float(page.get("width") or 612.0),
        float(page.get("height") or 792.0),
    )
    if not full_text:
        return []

    doc_id = page.get("doc_id") or page.get("rel_path") or ""
    page_num = int(page.get("page_num") or 1)
    chunks: list[ChunkRecord] = []
    cur_paras: list[str] = []
    cur_count = 0

    def emit(paras: list[str]) -> None:
        txt = "\n\n".join(paras).strip()
        if not txt:
            return
        chunks.append(
            {
                "chunk_hash": content_hash(txt, prefix="p:"),
                "kind": "prose",
                "text": txt,
                "html": "".join(f"<p>{html.escape(p)}</p>" for p in paras),
                "doc_ids": [doc_id] if doc_id else [],
                "page_num": page_num,
            }
        )

    for para in full_text.split("\n\n"):
        wcnt = len(para.split())
        if cur_paras and cur_count + wcnt > max_words:
            emit(cur_paras)
            cur_paras, cur_count = [], 0
        cur_paras.append(para)
        cur_count += wcnt

    if cur_paras:
        emit(cur_paras)
    return chunks
