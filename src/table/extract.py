#!/usr/bin/env python3
"""Extract PDF tables as CSV, HTML, and Markdown using PyMuPDF, Docling, or MinerU.

    bin/py src/table/extract.py --engine pymupdf --workers 8
    bin/py src/table/extract.py --engine docling --workers 2 --limit 3
"""
from __future__ import annotations

import argparse
import csv
import functools
import hashlib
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
import quarantine  # noqa: E402
MINERU_KIT = os.environ.get("MINERU_KIT") or shutil.which("mineru-kit") or str(Path.home() / ".local/share/uv/tools/mineru/bin/mineru-kit")


# ---------------------------------------------------------------- formatting helpers
def safe(name: str) -> str:
    return re.sub(r"[^\w.\-]+", "_", name)[:120]


def tasks(limit: int | None, groups: tuple[str, ...]) -> list[dict]:
    skip = quarantine.quarantined()
    rows = [r for r in json.loads(SCAN.read_text()) if r["group"][:8] in groups and r.get("source") not in skip]
    rows.sort(key=lambda r: (r["group"], r["document_id"]))
    return rows[:limit] if limit else rows


def clean_rows(rows: list[list]) -> list[list[str]]:
    return [[re.sub(r"\s+", " ", str(c or "")).strip() for c in row] for row in rows]


def to_csv(rows: list[list[str]]) -> str:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue()


def context_html(context_above: dict | None) -> str:
    """The heading / caption found above a table, as a small HTML block placed before the <table>."""
    if not (context_above and context_above.get("text")):
        return ""
    h, c = context_above.get("heading"), context_above.get("caption")
    parts = ([f"<strong>{html.escape(h)}</strong>"] if h else []) + ([f"<div>{html.escape(c)}</div>"] if c else [])
    return f'<div class="table-context" style="margin-bottom:6px;color:#334155">{" ".join(parts) or html.escape(context_above["text"])}</div>\n'


def context_md(context_above: dict | None) -> list[str]:
    if not (context_above and context_above.get("text")):
        return []
    out = [f"**{context_above['heading']}**"] if context_above.get("heading") else []
    if context_above.get("caption"):
        out.append(f"> {context_above['caption']}")
    return out + [""]


def to_html(rows: list[list[str]], context_above: dict | None = None, footnote: str | None = None) -> str:
    def tr(cells, tag):
        return "<tr>" + "".join(f"<{tag}>{html.escape(c)}</{tag}>" for c in cells) + "</tr>"
    head, body = (rows[:1], rows[1:]) if rows else ([], [])
    cols = max((len(r) for r in rows), default=1)
    prefix = context_html(context_above)
    tfoot = f"\n<tfoot><tr><td colspan=\"{cols}\" style=\"font-size:11px;color:#475569;border-top:1px dashed #94a3b8\">{html.escape(footnote)}</td></tr></tfoot>" if footnote else ""
    return (prefix + "<table>\n<thead>\n" + "\n".join(tr(r, "th") for r in head) + "\n</thead>\n<tbody>\n"
            + "\n".join(tr(r, "td") for r in body) + "\n</tbody>" + tfoot + "\n</table>\n")


def to_md(rows: list[list[str]], context_above: dict | None = None, footnote: str | None = None) -> str:
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    esc = lambda c: c.replace("|", "\\|")
    out: list[str] = context_md(context_above)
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


@functools.lru_cache(maxsize=1)
def _code_version() -> dict:
    """Which code made the output: hash of this file (always) plus git commit/dirty flag (when available)."""
    info = {"code_sha": hashlib.sha1(Path(__file__).read_bytes()).hexdigest()[:10], "git_commit": None, "git_dirty": None}
    try:
        git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, timeout=10, check=True).stdout.strip()  # noqa: E731
        info["git_commit"] = git("rev-parse", "--short", "HEAD")
        info["git_dirty"] = bool(git("status", "--porcelain", "--", "src/table", "src/detector_config.py", "src/boxes.py", "configs"))
    except Exception:  # noqa: BLE001 - not a git checkout / git missing: code_sha still identifies the code
        pass
    return info


def extractor_info(engine: str, cfg: dict | None = None) -> dict:
    """Provenance block written into tables.json so stale output can be found after the code changes."""
    info = {**_code_version(), "library": None, "config_sha": None}
    try:
        lib = {"pymupdf": "pymupdf", "docling": "docling", "mineru": "mineru"}[engine]
        from importlib import metadata
        info["library"] = f"{lib} {metadata.version(lib)}"
        if engine == "docling" and os.environ.get("DOCLING_SERVE_URL"):
            info["library"] = _docling_serve_version(os.environ["DOCLING_SERVE_URL"].rstrip("/"))
    except Exception:  # noqa: BLE001
        pass
    if cfg is not None:
        info["config_sha"] = hashlib.sha1(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()[:10]
    return info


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


class _BoxTable:
    """A one-column ruled box (stacked rows) PyMuPDF's find_tables ignores. Quacks like pymupdf's Table for the job loop."""
    col_count = 1

    def __init__(self, page, bbox, edges):
        self.page, self.bbox, self._edges = page, tuple(bbox), edges
        self.row_count = len(edges) - 1

    def extract(self):
        import pymupdf
        x0, _, x1, _ = self.bbox
        out = []
        for ya, yb in zip(self._edges, self._edges[1:]):
            txt = self.page.get_text("text", clip=pymupdf.Rect(x0 + 1, ya + 0.5, x1 - 1, yb - 0.5))
            out.append([" ".join(txt.split())])
        return out


def _merged_cover(spans: list[tuple[float, float]], lo: float, hi: float, tol: float = 3.0) -> bool:
    """True if the (y0, y1) spans, merged, cover [lo, hi] within tol."""
    cur = lo
    for a, b in sorted(spans):
        if a > cur + tol:
            break
        cur = max(cur, b)
    return cur >= hi - tol


def _one_column_boxes(page, found: list, tcfg: dict) -> list:
    """Stacked rows between full-width horizontal rules joined by left and right vertical rules (e.g. a banner / paragraph /
    banner / paragraph box). find_tables needs >= 2 columns, so these are missed. Returns _BoxTable objects."""
    pw = page.rect.width
    hl, vl = [], []
    for d in page.get_drawings():
        r = d.get("rect")
        if not r:
            continue
        if r.height <= 1.5 and r.width >= pw * 0.25:
            hl.append((round((r.y0 + r.y1) / 2, 1), r.x0, r.x1))
        elif r.width <= 1.5 and r.height >= 4:
            vl.append(((r.x0 + r.x1) / 2, r.y0, r.y1))
    if len(hl) < 3:
        return []
    out = []
    used: set[int] = set()
    hl.sort()
    for i, (y, x0, x1) in enumerate(hl):
        if i in used:
            continue
        chain, edges = [i], [y]
        for j in range(i + 1, len(hl)):
            yj, xj0, xj1 = hl[j]
            if j in used or abs(xj0 - x0) > 3 or abs(xj1 - x1) > 3:
                continue
            if yj - edges[-1] < 4:                       # same rule drawn twice
                continue
            left = [(a, b) for vx, a, b in vl if abs(vx - x0) <= 3]
            right = [(a, b) for vx, a, b in vl if abs(vx - x1) <= 3]
            if _merged_cover(left, edges[-1], yj) and _merged_cover(right, edges[-1], yj):
                chain.append(j)
                edges.append(yj)
            else:
                break
        if len(edges) >= tcfg.get("box_min_rows", 2) + 1:
            used.update(chain)
            bbox = (x0, edges[0], x1, edges[-1])
            if (bbox[3] - bbox[1]) < tcfg.get("min_height_pt", 24.0) or (x1 - x0) < pw * 0.4:
                continue
            if any(_overlaps(bbox, t.bbox) for t, _ in found):
                continue
            bt = _BoxTable(page, bbox, edges)
            rows = bt.extract()
            filled = [r[0] for r in rows if r[0]]
            if len(filled) >= max(2, len(rows) // 2 + 1):
                out.append(bt)
    return out


def _text_len(tab) -> int:
    return sum(len("".join(c.split())) for r in tab.extract() for c in r if c)


def _collapse_with_strict(page, tab, tcfg: dict):
    """strategy="lines" splits a table at every stray vertical edge, which gives many half-empty columns. When strategy=
    "lines_strict" finds the same box with the same rows, fewer columns and no less text, its grid is the real one: use it.
    Only tried for tables with >= 3 columns that are mostly empty (find_tables is the slow call, so it is not run for the rest)."""
    if tab.col_count < 3:
        return None
    rows = tab.extract()
    cells = [c for r in rows for c in r]
    if not cells or sum(1 for c in cells if c) / len(cells) > tcfg.get("strict_collapse_max_fill", 0.65):
        return None
    base = _text_len(tab)
    for st in page.find_tables(strategy="lines_strict").tables:
        if (st.row_count == tab.row_count and 2 <= st.col_count < tab.col_count
                and all(abs(a - b) <= 4 for a, b in zip(st.bbox, tab.bbox)) and _text_len(st) >= 0.98 * base):
            return st
    return None


def _page_tables(page, cfg: dict) -> list[tuple[object, str]]:
    tcfg = cfg.get("table", {})
    primary = tcfg.get("strategy", "lines")
    found = [
        (t, primary)
        for t in page.find_tables(strategy=primary).tables
        if t.row_count and t.col_count and _is_real_table(page, t, primary, tcfg)
    ]
    if primary == "lines" and tcfg.get("strict_collapse", True):
        collapsed = []
        for t, strat in found:
            st = _collapse_with_strict(page, t, tcfg)
            collapsed.append((st, "lines_strict") if st is not None else (t, strat))
        found = collapsed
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
    if tcfg.get("one_column_boxes", False):
        for bt in _one_column_boxes(page, found, tcfg):
            found.append((bt, "rules-1col"))
    found.sort(key=lambda pair: pair[0].bbox[1])
    return found


def page_uncertainty(page, page_recs: list[dict], cfg: dict) -> dict:
    """Continuous [0, 1] per-page uncertainty score for Milestone 3 routing (accept / docling / teacher)."""
    score = 0.0
    reasons: list[str] = []
    layout = cfg.get("layout", "")
    is_form = layout == "fillable-form"

    # 1. Borderline candidate rejected by _is_real_table (e.g. 'Plan costs', orphaned header, clipped grid)
    if not is_form:
        raw_lines = [t for t in page.find_tables(strategy="lines").tables if t.row_count and t.col_count]
        if len(raw_lines) > len(page_recs):
            # Ignore pure 1-row tiny banners (<20pt) so we only escalate real borderline tables
            real_dropped = [t for t in raw_lines if (t.bbox[3] - t.bbox[1]) >= 22.0 and (t.bbox[2] - t.bbox[0]) >= 80.0]
            if len(real_dropped) > len(page_recs):
                score += 0.50
                reasons.append("candidate_filtered_disagreement")

    # 2. Missed horizontal-rules-only / borderless table on non-form pages where strategy="lines" found 0
    if not is_form and not page_recs:
        alt = [
            t for t in page.find_tables(horizontal_strategy="lines", vertical_strategy="text").tables
            if t.row_count >= 2 and t.col_count >= 2 and (t.bbox[3] - t.bbox[1]) >= 36.0
        ]
        if alt:
            rows = clean_rows(alt[0].extract())
            filled = sum(1 for r in rows for c in r if c)
            if filled >= 6:
                score += 0.45
                reasons.append("hlines_text_disagreement")

    # 3. Quality signals on extracted tables
    for r in page_recs:
        unres = (r.get("footnote_check") or {}).get("unresolved") or []
        if unres:
            score += 0.35
            reasons.append(f"unresolved_footnote:{','.join(unres)}")
        if r.get("empty_ratio", 0.0) > 0.35:
            score += 0.35
            reasons.append("high_empty_cell_ratio")

    score = round(min(score, 1.0), 3)
    route = "escalate_teacher" if score >= 0.65 else ("escalate_docling" if score >= 0.35 else "accept")
    return {"score": score, "route": route, "reasons": reasons}


def pymupdf_job(task: dict, force: bool, layout_only: bool = False) -> dict:
    import pymupdf
    folder = OUT / "pymupdf" / task["group"] / safe(task["document_id"])
    done = folder / ("layout.json" if layout_only else "tables.json")
    if done.exists() and not force:
        return {"skipped": True}
    t0, tables, errors, layout, uncertain_pages = time.perf_counter(), [], [], {}, []
    page_seconds: dict[int, float] = {}
    folder.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(ROOT / task["source"]) as doc:
        first_size = (doc[0].rect.width, doc[0].rect.height) if len(doc) else None
        cfg = detector_config.load_config(task["group"] + "/" + task["source"], producer=doc.metadata.get("producer", ""), page_size=first_size)
        pages = task["table_pages"] if task.get("table_pages") else list(range(1, len(doc) + 1))
        for pno in pages:
            _tp = time.perf_counter()
            try:
                page = doc[pno - 1]
                pw, ph = round(page.rect.width, 2), round(page.rect.height, 2)
                prev_y1 = 0.0
                page_recs: list[dict] = []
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
                    filled_n = sum(1 for r in rows for c in r if c)
                    empty_ratio = round(1.0 - filled_n / max(len(rows) * max(cols, 1), 1), 3)
                    rec = {"file": base, "page": pno, "rows": len(rows), "cols": cols, "strategy": strat, "empty_ratio": empty_ratio}
                    if ctx:
                        rec["context_above"] = ctx
                    if fn_text:
                        rec["footnote"] = fn_text
                    if fn_check["markers"]:
                        rec["footnote_check"] = fn_check
                    tables.append(rec)
                    page_recs.append(rec)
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
                u = page_uncertainty(page, page_recs, cfg)
                if u["route"] != "accept":
                    uncertain_pages.append({"page": pno, **u})
            except Exception as e:  # noqa: BLE001
                errors.append({"page": pno, "error": f"{type(e).__name__}: {str(e)[:150]}"})
            finally:
                page_seconds[pno] = round(time.perf_counter() - _tp, 3)
    write_layout(folder, task, "pymupdf", layout)
    if not layout_only:
        (folder / "tables.json").write_text(json.dumps({
            "source": task["source"], "engine": "pymupdf", "family": cfg.get("family"), "extractor": extractor_info("pymupdf", cfg),
            "tables": tables, "uncertain_pages": uncertain_pages,
            "errors": errors, "seconds": (sec := round(time.perf_counter() - t0, 2)),
            "pages_processed": len(pages), "seconds_per_page": round(sec / max(1, len(pages)), 3),
            "page_seconds": {str(k): v for k, v in page_seconds.items()},
        }, indent=1))
    return {"tables": len(tables), "errors": len(errors)}


_CONV = None
_CONV_FORMAT = None
_CONV_READY = False


def _docling_page_seconds(res, convert_s: float) -> dict[str, float]:
    """Seconds Docling spent on each page. Docling profiles its stages (settings.debug.profile_pipeline_timings): parse, layout,
    layout post-processing, table structure and assembly are timed per page (layout per batch of pages, shared evenly over the batch);
    document-level steps are shared evenly. The shares are scaled so they add up to the measured convert time."""
    return _page_seconds_from([p.page_no for p in res.pages], {k: list(v.times) for k, v in res.timings.items()}, convert_s)


def _page_seconds_from(pages: list[int], t: dict[str, list[float]], convert_s: float) -> dict[str, float]:
    n = len(pages)
    if not n:
        return {}
    raw = [0.0] * n
    for stage in ("page_parse", "layout_postprocess", "table_structure", "page_assemble", "ocr"):
        for i, v in enumerate(t.get(stage, [])[:n]):
            raw[i] += v
    lay = t.get("layout", [])
    for j, v in enumerate(lay):   # one entry per batch of pages: split over that batch
        lo, hi = j * n // len(lay), (j + 1) * n // len(lay)
        for i in range(lo, hi):
            raw[i] += v / max(1, hi - lo)
    shared = sum(sum(t.get(k, [])) for k in ("doc_assemble", "reading_order", "doc_enrich")) / n
    raw = [r + shared for r in raw]
    tot = sum(raw) or 1.0
    return {str(pn): round(convert_s * r / tot, 3) for pn, r in zip(pages, raw)}


def docling_serve_url() -> str:
    """DOCLING_SERVE_URL (e.g. http://127.0.0.1:5001) makes docling_job convert through a running docling-serve instead of in-process."""
    return os.environ.get("DOCLING_SERVE_URL", "").rstrip("/")


@functools.lru_cache(maxsize=1)
def _docling_serve_version(url: str) -> str:
    import requests
    try:
        v = requests.get(url + "/version", timeout=10).json()
        return f"docling {v.get('docling')} via docling-serve {v.get('docling-serve')}"
    except Exception:  # noqa: BLE001
        return "docling via docling-serve"


def _convert_via_server(url: str, src: Path, lo: int, hi: int):
    """Convert pages lo..hi of a PDF with docling-serve. Returns (DoclingDocument, per-page seconds). Model load happens once, in the
    server, so there is none to count here; the server's own processing_time is the convert time."""
    import requests
    from docling_core.types.doc import DoclingDocument

    with src.open("rb") as fh:
        key = os.environ.get("DOCLING_SERVE_API_KEY", "")   # set when the server (e.g. a Colab tunnel) requires X-Api-Key
        r = requests.post(url + "/v1/convert/file", files={"files": (src.name, fh, "application/pdf")}, timeout=5200,
                          headers={"X-Api-Key": key} if key else {},
                          data={"to_formats": "json", "do_ocr": "false", "include_images": "false", "do_table_structure": "true",
                                "page_range": [str(lo), str(hi)]})
    r.raise_for_status()
    body = r.json()
    if body.get("status") not in ("success", "partial_success"):
        raise RuntimeError(f"docling-serve status {body.get('status')}: {str(body.get('errors'))[:200]}")
    doc = DoclingDocument.model_validate(body["document"]["json_content"])
    pages = sorted(int(k) for k in doc.pages)
    t = {k: list(v.get("times", [])) for k, v in (body.get("timings") or {}).items()}
    return doc, _page_seconds_from(pages, t, float(body.get("processing_time") or 0.0))


def _docling_contexts(doc) -> dict:
    """Heading and caption for each Docling table, in the same shape PyMuPDF's context_above uses.
    The heading is the closest section header / title before the table in reading order (it can be on an earlier page:
    heading_page says where); heading_path is the whole chain of parent headings ending in it; the caption is Docling's own
    caption for the table."""
    from docling_core.types.doc import DocItemLabel
    from docling_core.types.doc.document import TableItem

    out: dict = {}
    head = None
    path: list[tuple[int, str]] = []   # open headings, outermost first: (level, text); same rule as Docling's HierarchicalChunker
    for item, _lvl in doc.iterate_items():
        if getattr(item, "label", None) in (DocItemLabel.SECTION_HEADER, DocItemLabel.TITLE):
            txt = " ".join((getattr(item, "text", "") or "").split())
            if txt:
                head = item
                lvl = 0 if item.label == DocItemLabel.TITLE else getattr(item, "level", 1)
                while path and path[-1][0] >= lvl:
                    path.pop()
                path.append((lvl, txt))
        elif isinstance(item, TableItem):
            h = " ".join(head.text.split()) if head else ""
            try:
                cap = " ".join((item.caption_text(doc) or "").split())
            except Exception:  # noqa: BLE001
                cap = ""
            if not (h or cap):
                continue
            ctx = {"heading": h, "heading_path": [t for _l, t in path], "caption": cap,
                   "text": " ".join(x for x in (h, cap) if x), "source": "docling"}
            if head is not None and head.prov and item.prov:
                hp, tp = head.prov[0], item.prov[0]
                ctx["heading_page"] = hp.page_no
                if hp.page_no == tp.page_no:   # same page: where the heading sits (top-left origin, PDF points)
                    b = hp.bbox.to_top_left_origin(doc.pages[hp.page_no].size.height)
                    ctx["bbox"] = [round(v, 2) for v in (b.l, b.t, b.r, b.b)]
            out[item.self_ref] = ctx
    return out


def docling_job(task: dict, force: bool, layout_only: bool = False) -> dict:
    global _CONV, _CONV_FORMAT, _CONV_READY
    folder = OUT / "docling" / task["group"] / safe(task["document_id"])
    done = folder / ("layout.json" if layout_only else "tables.json")
    if done.exists() and not force:
        return {"skipped": True}
    serve = docling_serve_url()
    if _CONV is None and not serve:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.datamodel.settings import settings
        settings.debug.profile_pipeline_timings = True   # per-stage times, used for the per-page seconds below
        opts = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
        _CONV = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
        _CONV_FORMAT = InputFormat.PDF
    load_s = 0.0
    if not serve and not _CONV_READY:   # models load lazily on first use: do it here so `seconds` is pure processing time
        tl = time.perf_counter()
        _CONV.initialize_pipeline(_CONV_FORMAT)
        load_s, _CONV_READY = round(time.perf_counter() - tl, 2), True
    t0, tables, errors, layout = time.perf_counter(), [], [], {}
    page_seconds: dict[str, float] = {}
    folder.mkdir(parents=True, exist_ok=True)
    if task.get("table_pages"):
        lo, hi = min(task["table_pages"]), max(task["table_pages"])
    else:   # no page list (group tasks): the whole PDF
        import pymupdf
        with pymupdf.open(ROOT / task["source"]) as _d:
            lo, hi = 1, max(1, len(_d))
    try:
        if serve:
            doc, page_seconds = _convert_via_server(serve, ROOT / task["source"], lo, hi)
        else:
            tc = time.perf_counter()
            res = _CONV.convert(str(ROOT / task["source"]), page_range=(lo, hi))
            page_seconds = _docling_page_seconds(res, time.perf_counter() - tc)
            doc = res.document
        ctxs = _docling_contexts(doc)
        if not layout_only:   # whole-document markdown from Docling, named after the PDF
            md_name = f"{Path(task['source']).stem}.md"
            (folder / md_name).write_text(doc.export_to_markdown(), encoding="utf-8")
        seen: dict[int, int] = {}
        for tab in doc.tables:
            page = tab.prov[0].page_no if tab.prov else 0
            n = seen[page] = seen.get(page, -1) + 1
            base = f"p{page:04d}-t{n}"
            df = tab.export_to_dataframe(doc)
            rows = clean_rows([list(map(str, df.columns))] + df.values.tolist())
            ctx = ctxs.get(tab.self_ref)
            if not layout_only:
                (folder / f"{base}.csv").write_text(df.to_csv(index=False), encoding="utf-8")
                (folder / f"{base}.html").write_text(context_html(ctx) + tab.export_to_html(doc), encoding="utf-8")
                (folder / f"{base}.md").write_text("\n".join(context_md(ctx)) + ("\n" if ctx else "") + tab.export_to_markdown(doc) + "\n", encoding="utf-8")
            tables.append({"file": base, "page": page, "rows": len(rows), "cols": df.shape[1], **({"context_above": ctx} if ctx else {})})
            if tab.prov:
                ph = doc.pages[page].size.height
                b = tab.prov[0].bbox.to_top_left_origin(ph)
                layout[base] = {
                    "page": page, "bbox": [round(v, 2) for v in (b.l, b.t, b.r, b.b)],
                    "page_w": round(doc.pages[page].size.width, 2), "page_h": round(ph, 2),
                    "rows": len(rows), "cols": int(df.shape[1]), **({"context_above": ctx} if ctx else {}),
                }
    except Exception as e:  # noqa: BLE001
        errors.append({"error": f"{type(e).__name__}: {str(e)[:200]}"})
    write_layout(folder, task, "docling", layout)
    if not layout_only:
        (folder / "tables.json").write_text(json.dumps({
            "source": task["source"], "engine": "docling", "extractor": extractor_info("docling"), "page_range": [lo, hi],
            "markdown": md_name if "md_name" in locals() else None,
            "tables": tables, "errors": errors, "seconds": (sec := round(time.perf_counter() - t0, 2)),
            "pages_processed": hi - lo + 1, "seconds_per_page": round(sec / (hi - lo + 1), 3),
            "model_load_seconds": load_s,   # excluded from `seconds`; 0 when this process already had the models loaded
            "page_seconds": page_seconds,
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
        "source": task["source"], "engine": "mineru", "extractor": extractor_info("mineru"), "pages": pages,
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


def _tasks_from_group_dirs(group_prefixes: tuple[str, ...] | None, limit: int | None) -> list[dict]:
    """Build extraction tasks directly from group-NN-*/files.txt (works across all 60 groups)."""
    rows: list[dict] = []
    skip = quarantine.quarantined()
    timeouts = quarantine.timeouts()
    for gdir in sorted(ROOT.glob("group-*")):
        if not gdir.is_dir():
            continue
        if group_prefixes and gdir.name[:8] not in group_prefixes:
            continue
        fl = gdir / "files.txt"
        if not fl.exists():
            continue
        for line in fl.read_text().splitlines():
            rel = line.strip()
            if rel and rel not in skip and (ROOT / rel).is_file():
                rows.append({"group": gdir.name, "document_id": Path(rel).stem, "source": rel, "table_pages": None,
                             **({"timeout_s": timeouts[rel]} if rel in timeouts else {})})
    return rows[:limit] if limit else rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=["pymupdf", "docling", "mineru", "both"], default="both")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--groups", default="01,02,03,04,05")
    ap.add_argument("--all-groups", action="store_true", help="Scan all 60 group-*/files.txt folders")
    ap.add_argument("--from-groups", action="store_true", help="Read PDFs from group-NN-*/files.txt instead of pdfs-with-tables.json")
    ap.add_argument("--pdf", help="Re-extract a single PDF (scans all pages with detector_config + footnote/context pass)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--layout-only", action="store_true")
    ap.add_argument("--no-postprocess", action="store_true")
    a = ap.parse_args()
    if a.pdf:
        rows = [_task_for_pdf(a.pdf)]
    elif a.all_groups:
        rows = _tasks_from_group_dirs(None, a.limit)
    elif a.from_groups:
        rows = _tasks_from_group_dirs(tuple(f"group-{g.strip()}" for g in a.groups.split(",")), a.limit)
    else:
        rows = tasks(a.limit, tuple(f"group-{g.strip()}" for g in a.groups.split(",")))
    print(f"{len(rows)} PDFs with tables")
    for eng in (["pymupdf", "docling"] if a.engine == "both" else [a.engine]):
        run(eng, rows, a.workers, a.force or bool(a.pdf), a.layout_only)
    if not a.layout_only and not a.no_postprocess:
        import merge
        merge.postprocess(a.engine, a.limit)


if __name__ == "__main__":
    main()
