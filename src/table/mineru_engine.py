"""MinerU as a table engine: runs the local `mineru-kit parse` (hybrid layout + VLM, its own uv tool environment, Python 3.12) on chosen pages
and turns its middle JSON into tables with a box, HTML (MinerU's own, merged cells kept) and a cell grid.

    from mineru_engine import mineru_tables
    mineru_tables("pdfs/x.pdf", [5, 6])   # -> [{"page", "bbox" (PDF points, origin top-left), "html", "rows", "continues_prev"}]

Slow: about 10-15 s per page on this Mac (the VLM runs on CPU/Metal through llama.cpp), plus a few seconds to load. Use it on the
pages you care about, not the whole corpus. The models must already be cached (they are: ~/.cache/huggingface); no network is used.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path

MINERU_KIT = os.environ.get("MINERU_KIT") or shutil.which("mineru-kit") or str(Path.home() / ".local/share/uv/tools/mineru/bin/mineru-kit")


class _Grid(HTMLParser):
    """<table> -> list of rows; colspan/rowspan cells repeat their text over the cells they cover."""
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.pending: dict[tuple[int, int], str] = {}   # (row, col) -> text carried down by rowspan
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
            while (r, len(row)) in self.pending:           # skip columns taken by a rowspan from above
                row.append(self.pending[(r, len(row))])
            c0 = len(row)
            rs, cs = self.span
            row.extend([text] * cs)
            for dr in range(1, rs):
                for dc in range(cs):
                    self.pending[(r + dr, c0 + dc)] = text
            self.cell = None


def html_to_rows(html: str) -> list[list[str]]:
    g = _Grid()
    g.feed(html)
    rows = [r for r in g.rows if r]
    width = max((len(r) for r in rows), default=0)
    return [r + [""] * (width - len(r)) for r in rows]


def mineru_tables(pdf: str | Path, pages: list[int]) -> list[dict]:
    """Tables MinerU finds on the given 1-based pages of `pdf`."""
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
                    out.append({"page": page, "bbox": [round(x0 * w, 2), round(y0 * h, 2), round(x1 * w, 2), round(y1 * h, 2)],
                                "html": body["content"], "rows": rows, "continues_prev": bool(b.get("continues_prev"))})
    return out
