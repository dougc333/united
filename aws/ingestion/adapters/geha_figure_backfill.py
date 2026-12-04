"""Give an older geha visual-review run (such as the EY/LIMRA runs) the per-page figure files that newer runs
(such as ``kff-2025-visual-human-review``) have, using only what is already in the run. No model calls.

  python3 -m ingestion.adapters.geha_figure_backfill --run-dir <run> [--dry-run]

For each ``pages/page-NNN/segments/regions.json`` it writes, next to ``page.md``:

  neon-bounding-boxes.json   the page's figure boxes in the newer file's shape (coordinates 0..1000)
  figures-overlay.png        copied from ``segments/figures-overlay.png``
  figure-chunks.jsonl/.md    one chunk per figure, text built from ``segments/figure-NN/final.html``
                             (heading, question and notes, data table; the decorative ``aria-hidden`` drawing is dropped)

Only missing files are written; an existing file is never changed. Chunks start as ``review_status: pending``.
The newer runs' ``spec/`` folders (table geometry and extraction specs) are not recreated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

SKIP_TAGS = {"style", "script", "title", "head"}
BLOCK = {"p", "h1", "h2", "h3", "h4", "figcaption", "caption", "li", "div", "section", "figure", "main", "br"}
VOID = {"br", "img", "hr", "meta", "link", "input", "col", "area", "base", "source", "wbr"}


class _FigureText(HTMLParser):
    """HTML -> Markdown-ish text. Drops style/script and anything inside ``aria-hidden="true"``."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.cur: list[str] = []
        self.hide = 0
        self.skip = 0
        self.stack: list[tuple[str, bool]] = []
        self.rows: list[list[str]] | None = None
        self.row: list[str] | None = None
        self.cell: list[str] | None = None
        self.caption: list[str] | None = None
        self.head_h: str | None = None

    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", " ".join(self.cur)).strip()
        if text:
            self.out.append(text)
        self.cur = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in VOID:
            if tag == "br" and not (self.hide or self.skip):
                self.cur.append(" ")
            return
        hid = a.get("aria-hidden") == "true"
        self.stack.append((tag, hid))
        self.hide += hid
        self.skip += tag in SKIP_TAGS
        if self.hide or self.skip:
            return
        if tag == "table":
            self._flush(); self.rows = []
        elif tag == "tr" and self.rows is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag == "caption":
            self._flush(); self.caption = []
        elif tag in BLOCK and self.rows is None:
            self._flush()
            if tag in ("h1", "h2", "h3", "h4"):
                self.head_h = "#" * int(tag[1]) + " "

    def handle_endtag(self, tag):
        if tag in VOID or not self.stack:
            return
        while self.stack and self.stack[-1][0] != tag:     # tolerate unclosed tags
            self.stack.pop()
        if not self.stack:
            return
        _, hid = self.stack.pop()
        self.hide -= hid
        self.skip -= tag in SKIP_TAGS
        if self.hide or self.skip:
            return
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", " ".join(self.cell)).strip()); self.cell = None
        elif tag == "tr" and self.row is not None and self.rows is not None:
            if any(self.row):
                self.rows.append(self.row)
            self.row = None
        elif tag == "caption" and self.caption is not None:
            text = re.sub(r"\s+", " ", " ".join(self.caption)).strip()
            if text:
                self.out.append(text)
            self.caption = None
        elif tag == "table" and self.rows is not None:
            self._table(self.rows); self.rows = None
        elif tag in BLOCK and self.rows is None:
            if self.head_h and self.cur:
                self.cur[0] = self.head_h + self.cur[0]
            self.head_h = None
            self._flush()

    def handle_data(self, data):
        if self.hide or self.skip:
            return
        if self.cell is not None:
            self.cell.append(data)
        elif self.caption is not None:
            self.caption.append(data)
        elif self.rows is None:
            self.cur.append(data)

    def _table(self, rows):
        width = max((len(r) for r in rows), default=0)
        if not width:
            return
        rows = [r + [""] * (width - len(r)) for r in rows]
        esc = lambda s: s.replace("|", "\\|")
        lines = ["| " + " | ".join(esc(c) for c in rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
        lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows[1:]]
        self.out.append("\n".join(lines))

    def text(self) -> str:
        self._flush()
        return "\n\n".join(self.out)


def html_to_text(html: str) -> str:
    p = _FigureText()
    p.feed(html)
    p.close()
    return p.text()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _label_title(html: str, fallback: str) -> str:
    label = re.search(r'class="fig-label"[^>]*>(.*?)</p>', html, re.S)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    strip = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()
    parts = [strip(m.group(1)) for m in (label, h1) if m]
    return " ".join(p for p in parts if p) or fallback


def backfill_page(run: Path, page_dir: Path, run_id: str, dry: bool) -> tuple[list[str], list[str]]:
    """Returns (files written, warnings) for one page."""
    seg = page_dir / "segments"
    reg_path = seg / "regions.json"
    if not reg_path.is_file():
        return [], []
    page = int(page_dir.name.split("-")[1])
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    regions = reg.get("regions") or []
    batch = json.loads((seg / "batch.json").read_text(encoding="utf-8")) if (seg / "batch.json").is_file() else {}
    batch_by_id = {f.get("id"): f for f in batch.get("figures", [])}
    written: list[str] = []
    warnings: list[str] = []

    def put(name: str, data: str | bytes | Path) -> None:
        target = page_dir / name
        if target.exists():
            return
        written.append(f"page-{page:03d}/{name}")
        if dry:
            return
        if isinstance(data, Path):
            shutil.copyfile(data, target)
        else:
            target.write_text(data, encoding="utf-8") if isinstance(data, str) else target.write_bytes(data)

    boxes = {"schema_version": 1, "page": page, "source_model": None,
             "converted_from": "segments/regions.json", "coordinate_system": reg.get("coordinate_system", "normalized_0_1000"),
             "regions": []}
    chunks, md = [], []
    for i, r in enumerate(regions, 1):
        fid = re.sub(r"^figure-", "", str(r.get("id", i)))
        boxes["regions"].append({"id": fid, "kind": r.get("kind"), "title": r.get("title"),
                                 "reading_order": r.get("reading_order", i), "x1": r["x1"], "y1": r["y1"],
                                 "x2": r["x2"], "y2": r["y2"], "pixel_box": r.get("pixel_box")})
        html_path = seg / f"figure-{i:02d}" / "final.html"
        if not html_path.is_file():
            warnings.append(f"page {page}: figure {fid} has no segments/figure-{i:02d}/final.html; no chunk written")
            continue
        html = html_path.read_text(encoding="utf-8")
        text = html_to_text(html)
        if not text.strip():
            warnings.append(f"page {page}: figure {fid} html produced no text; no chunk written")
            continue
        section = _label_title(html, r.get("title") or f"Figure {fid}")
        meta = batch_by_id.get(r.get("id")) or {}
        crop = seg / (r.get("image") or "")
        arts = {"source_pdf": page_dir / "source.pdf", "source_png": page_dir / "source.png",
                "page_markdown": page_dir / "page.md", "figure_crop": crop, "figure_html": html_path}
        rel = {k: str(v.relative_to(run)) for k, v in arts.items() if v.is_file()}
        chunks.append({
            "chunk_id": f"page-{page:03d}-figure-{fid}", "pages": [page], "section": section,
            "content_type": "figure", "text": text, "contextualized_text": f"{section}\n\n{text}",
            "review_status": "pending",
            "provenance": {"schema_version": 1, "run_id": run_id, "pdf_page": page,
                           "figure": {"id": fid, "kind": r.get("kind"), "title": r.get("title"), "reading_order": r.get("reading_order", i)},
                           "bounding_box": {"coordinate_system": "normalized_0_1000",
                                            "normalized_0_1000": [r["x1"], r["y1"], r["x2"], r["y2"]],
                                            "pixels": r.get("pixel_box")},
                           "extraction": {"model": batch.get("model"), "status": meta.get("status"),
                                          "iterations": len(meta.get("iterations") or [])},
                           "artifacts": rel,
                           "artifact_sha256": {k: _sha(run / v) for k, v in rel.items()},
                           "backfilled_from": "segments/regions.json + segments/figure-NN/final.html"}})
        md.append(text)
    if regions:
        put("neon-bounding-boxes.json", json.dumps(boxes, indent=2) + "\n")
        overlay = seg / "figures-overlay.png"
        if overlay.is_file():
            put("figures-overlay.png", overlay)
    if chunks:
        put("figure-chunks.jsonl", "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in chunks))
        put("figure-chunks.md", "\n\n".join(md) + "\n")
    return written, warnings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true", help="list what would be written, write nothing")
    a = ap.parse_args(argv)
    run = a.run_dir.resolve()
    manifest = json.loads((run / "run-manifest.json").read_text(encoding="utf-8")) if (run / "run-manifest.json").is_file() else {}
    run_id = manifest.get("run_id") or run.name
    written, warnings, pages = [], [], 0
    for page_dir in sorted((run / "pages").glob("page-*")):
        w, warn = backfill_page(run, page_dir, run_id, a.dry_run)
        written += w
        warnings += warn
        pages += bool(w)
    for line in warnings:
        print("warning:", line, file=sys.stderr)
    print(f"{'would write' if a.dry_run else 'wrote'} {len(written)} files on {pages} pages ({len(warnings)} warnings)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
