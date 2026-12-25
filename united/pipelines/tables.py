"""Category 3: Native tables — $0 Docling HTML cleanup + footnote capture + Row-Bleed QA + LM fallback."""
from __future__ import annotations

import html
from html.parser import HTMLParser
import re
import statistics

from united.llm import OutputTruncated, image_message
from united.tokenizer import content_hash, numeric_tokens
from united.types import ChunkRecord, DoclingCallable, DoclingTable, LMCallable, PageData, TableResult, WordBox

_FOOTNOTE_START_RE = re.compile(r"^(?:\*+|†|‡|§|note(?:s)?\s*:|\d{1,2}[.)]\s+[A-Za-z])", re.I)
_ORPHAN_BLEED_RE = re.compile(r"^\$?\d[\d,.]*%?\s+(?:maximum|minimum|limit|co-?payment|copay)\b", re.I)
_MOJIBAKE_RE = re.compile(r"(?:\ufffd|GLYPH<)")

REPAIR_SYSTEM_PROMPT = """Convert the PDF table page into clean HTML <table>...</table> (plus <p> for footnotes).
Rules:
1. Copy every number, dollar amount, percentage, and medication/service name verbatim.
2. Keep each wrapped row inside a single <tr> — never bleed the end of one row's sentence into the next row.
3. Emit ONLY valid HTML (<table>, <thead>, <tbody>, <tr>, <th>, <td>, <p>)."""


class _SimpleTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._in_cell = False
        self._cur_row: list[str] | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t == "tr":
            self._cur_row = []
        elif t in ("td", "th") and self._cur_row is not None:
            self._in_cell = True
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._in_cell and self._cur_row is not None:
            self._cur_row.append(" ".join("".join(self._buf).split()))
            self._in_cell = False
        elif t == "tr" and self._cur_row is not None:
            if any(self._cur_row):
                self.rows.append(self._cur_row)
            self._cur_row = None


def strip_table_wrappers(raw_html: str) -> str:
    """Strip `<div class="table-context">` wrappers so only clean `<table>...</table>` remains."""
    idx = (raw_html or "").lower().find("<table")
    if idx < 0:
        return ""
    end = raw_html.lower().rfind("</table>")
    return raw_html[idx : end + 8] if end >= idx else raw_html[idx:]


def _capture_below_bbox_footnotes(words: list[WordBox], bbox: list[float], page_h: float) -> str:
    if not words or len(bbox) < 4:
        return ""
    _, _, _, by1 = bbox
    y_max = min(by1 + 95.0, page_h * 0.93)
    below = [w for w in words if (by1 - 2.0) <= 0.5 * (w["y0"] + w["y1"]) <= y_max]
    if not below:
        return ""
    below.sort(key=lambda w: (round(w["y0"] / 3.5), w["x0"]))
    lines: list[str] = []
    cur_y = -999.0
    buf: list[WordBox] = []
    for w in below:
        if abs(w["y0"] - cur_y) > 3.5:
            if buf:
                buf.sort(key=lambda x: x["x0"])
                lines.append(" ".join(x["text"] for x in buf).strip())
            buf = [w]
            cur_y = w["y0"]
        else:
            buf.append(w)
    if buf:
        buf.sort(key=lambda x: x["x0"])
        lines.append(" ".join(x["text"] for x in buf).strip())

    notes: list[str] = []
    capturing = False
    for ln in lines:
        if _FOOTNOTE_START_RE.search(ln):
            capturing = True
            notes.append(ln)
        elif capturing and len(ln.split()) <= 25:
            notes.append(ln)
        elif capturing:
            break
    return " ".join(notes).strip()


def _audit_single_table(tb: DoclingTable, words: list[WordBox], clean_html: str, rows: list[list[str]]) -> list[str]:
    issues: list[str] = []
    if not clean_html or not rows:
        return ["empty_table_html"]
    if _MOJIBAKE_RE.search(clean_html):
        issues.append("garbled_glyph_encoding")

    # Inside-bbox unique-set numeric token recall check
    bbox = tb.get("bbox") or []
    if words and len(bbox) == 4:
        bx0, by0, bx1, by1 = bbox
        in_words = [
            w["text"]
            for w in words
            if (bx0 - 3.0) <= 0.5 * (w["x0"] + w["x1"]) <= (bx1 + 3.0)
            and (by0 - 3.0) <= 0.5 * (w["y0"] + w["y1"]) <= (by1 + 3.0)
        ]
        exp_nums = set(numeric_tokens(" ".join(in_words)))
        got_nums = set(numeric_tokens(" ".join(c for r in rows for c in r)))
        if exp_nums:
            recall = len(exp_nums & got_nums) / len(exp_nums)
            if recall < 0.95:
                issues.append(f"low_bbox_num_recall:{recall:.2f}")

    # Structural row-bleed & orphan-split check (e.g. "$12.00 maximum." bled into next row, or blank first col w/ copay)
    for r_idx, row in enumerate(rows[1:], start=1):
        first = (row[0] if row else "").strip()
        prev_row = rows[r_idx - 1]
        for c_idx, cell in enumerate(row[1:], start=1):
            c_txt = cell.strip()
            prev_cell = (prev_row[c_idx] if c_idx < len(prev_row) else "").strip()
            if _ORPHAN_BLEED_RE.search(c_txt) and prev_cell and not prev_cell.endswith((".", ":", ";")):
                issues.append(f"cross_row_bleed:row_{r_idx}")
                break
        if (not first or first.startswith("(")) and len(row) >= 2 and any("$" in c for c in row[1:]):
            issues.append(f"orphan_split_row:row_{r_idx}")

    return issues


def extract_tables(
    page: PageData,
    docling: DoclingCallable,
    lm: LMCallable | None = None,
) -> TableResult:
    """Run $0 Docling cleanup + footnote capture + Row-Bleed QA; escalate to `lm` only on QA fail."""
    words = page.get("words") or []
    page_h = float(page.get("height") or 792.0)
    doc_id = page.get("doc_id") or page.get("rel_path") or ""
    page_num = int(page.get("page_num") or 1)

    raw_tables = docling(page) or []
    if not raw_tables:
        qa_issues = ["docling_zero_tables"]
    else:
        qa_issues = []

    records: list[ChunkRecord] = []
    html_parts: list[str] = []

    for tb in raw_tables:
        clean = strip_table_wrappers(tb.get("html") or "")
        parser = _SimpleTableParser()
        parser.feed(clean)
        rows = parser.rows
        max_cols = max((len(r) for r in rows), default=0)
        non_empty_lens = [len(c) for r in rows for c in r if c]
        med_len = statistics.median(non_empty_lens) if non_empty_lens else 0.0

        # $0 deterministic reclassification: 1-column / boxed-prose fake table -> prose chunk
        if rows and (max_cols < 2 or med_len > 200.0):
            prose_txt = "\n".join(" ".join(r) for r in rows).strip()
            p_html = f"<p>{html.escape(prose_txt)}</p>"
            records.append(
                {
                    "chunk_hash": content_hash(prose_txt, prefix="p:"),
                    "kind": "prose",
                    "text": prose_txt,
                    "html": p_html,
                    "doc_ids": [doc_id] if doc_id else [],
                    "page_num": page_num,
                }
            )
            html_parts.append(p_html)
            continue

        issues = _audit_single_table(tb, words, clean, rows)
        qa_issues.extend(issues)

        footnote = _capture_below_bbox_footnotes(words, tb.get("bbox") or [], page_h)
        heading = (tb.get("heading") or tb.get("caption") or "").strip()
        block_html = clean
        if footnote and footnote.lower() not in clean.lower():
            block_html += f"\n<p class=\"table-footnote\">{html.escape(footnote)}</p>"
        text_repr = "\n".join(filter(None, [heading, "\n".join(" | ".join(r) for r in rows), footnote]))
        records.append(
            {
                "chunk_hash": content_hash(text_repr, prefix="t:"),
                "kind": "table",
                "text": text_repr,
                "html": block_html,
                "doc_ids": [doc_id] if doc_id else [],
                "page_num": page_num,
            }
        )
        html_parts.append(block_html)

    if not qa_issues:
        return {
            "html": "\n".join(html_parts),
            "tables": records,
            "qa_passed": True,
            "qa_issues": [],
            "used_lm_fallback": False,
        }

    # Escalate to 1-shot LM fallback ONLY when QA failed and an LM is injected
    if lm is not None:
        word_dump = "\n".join(f"({w['x0']:.0f},{w['y0']:.0f}) {w['text']}" for w in words[:900])
        png = page.get("png_bytes")
        user_msg = (
            image_message(f"Positioned PDF words:\n{word_dump}", png)
            if png
            else {"role": "user", "content": f"Positioned PDF words:\n{word_dump}"}
        )
        try:
            reply = lm([{"role": "system", "content": REPAIR_SYSTEM_PROMPT}, user_msg])
        except OutputTruncated as exc:
            reply = exc.text
        repaired = strip_table_wrappers(reply) or reply.strip()
        if "<table" in repaired.lower():
            p2 = _SimpleTableParser()
            p2.feed(repaired)
            txt2 = "\n".join(" | ".join(r) for r in p2.rows) or repaired
            rec: ChunkRecord = {
                "chunk_hash": content_hash(txt2, prefix="t:"),
                "kind": "table",
                "text": txt2,
                "html": repaired,
                "doc_ids": [doc_id] if doc_id else [],
                "page_num": page_num,
            }
            return {
                "html": repaired,
                "tables": [rec],
                "qa_passed": True,
                "qa_issues": qa_issues,
                "used_lm_fallback": True,
            }

    return {
        "html": "\n".join(html_parts),
        "tables": records,
        "qa_passed": False,
        "qa_issues": qa_issues,
        "used_lm_fallback": False,
    }
