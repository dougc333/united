"""Serve the RSI UI and its API from inside rsi/ (standard library plus core.py).

    .venv/bin/python server.py            # http://127.0.0.1:8620
"""

from __future__ import annotations

import bisect
import collections
import difflib
import html as html_lib
import json
import mimetypes
import re
import uuid
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pymupdf
import core

DIST = core.HERE / "ui" / "dist"
CORPUS_ROOT = core.HERE.parent.resolve()
PORT = 8620
_VECTOR_CACHE: tuple[float, dict, dict] = (0.0, {}, {})
_CASE_META_CACHE: dict[str, dict] = {}
_PAGE_CODE_RE = re.compile(r"^(?:\d{1,4}|[A-Z]{1,4}\d{5,}(?:[-_]\w+)?|page\s+\d+(?:\s+of\s+\d+)?)$", re.I)


def _infer_table_grid(page_words: list, tb: dict) -> tuple[list[float], list[float]]:
    """Fast word-aligned row Y-dividers and column X-dividers inside a table bbox."""
    x0, y0, x1, y1 = tb["bbox"]
    words = [w for w in page_words if w[0] >= x0 - 4 and w[2] <= x1 + 4 and y0 - 2 <= (w[1] + w[3]) / 2 <= y1 + 2]
    lines: list[list] = []
    for w in sorted(words, key=lambda a: ((a[1] + a[3]) / 2, a[0])):
        cy = (w[1] + w[3]) / 2
        if lines and abs(cy - lines[-1][0]) <= 3.5:
            lines[-1][1].append(w)
        else:
            lines.append([cy, [w]])
    rows = tb["rows"]
    ncols = max((len(r) for r in rows), default=0)
    col_x0s: list[list[float]] = [[] for _ in range(ncols)]
    row_top_ys: list[float] = []
    li = 0
    for r in rows:
        first_toks = [t for cell in r for t in core.tokens(cell)][:3]
        if not first_toks:
            continue
        matched_li = None
        for j in range(li, min(len(lines), li + 12)):
            ltoks = [t for w in lines[j][1] for t in core.tokens(w[4])]
            if first_toks[0] in ltoks:
                matched_li = j
                break
        if matched_li is not None:
            top_y = min(w[1] for w in lines[matched_li][1])
            row_top_ys.append(round(top_y, 1))
            cand_words = [w for j in range(matched_li, min(len(lines), matched_li + 3)) for w in lines[j][1]]
            for ci in range(1, len(r)):
                ct = core.tokens(r[ci])
                if not ct:
                    continue
                for w in cand_words:
                    if ct[0] in core.tokens(w[4]) and w[0] > x0 + 10:
                        col_x0s[ci].append(w[0])
                        break
            li = matched_li + 1
    row_ys = [y for y in row_top_ys[1:] if y0 + 4 < y < y1 - 4]
    col_xs: list[float] = []
    for ci in range(1, ncols):
        xs = sorted(col_x0s[ci])
        if xs:
            med = xs[len(xs) // 4]
            if x0 + 6 < med < x1 - 6 and (not col_xs or med - col_xs[-1] > 8):
                col_xs.append(round(med - 3.0, 1))
    return row_ys, col_xs


def _infer_col_role(cells: list[str], exact_graded: bool) -> str:
    non_empty = [c.strip() for c in cells if c.strip()]
    if not non_empty:
        return "empty"
    if exact_graded:
        return "name (exact)"
    n = len(non_empty)
    currency = sum(1 for c in non_empty if "$" in c or "%" in c or "copay" in c.lower() or "copago" in c.lower())
    numeric = sum(1 for c in non_empty if any(ch.isdigit() for ch in c))
    short_code = sum(1 for c in non_empty if len(c) <= 8)
    if currency >= n * 0.4:
        return "currency / copay"
    if short_code >= n * 0.75:
        return "code / tier"
    if numeric >= n * 0.6:
        return "numeric"
    return "text / notes"


def case_layout_and_schema(case: dict) -> dict:
    """Compute cached layout (PDF bboxes + inferred grid + notes bbox) and schema per table."""
    cid = case["id"]
    if cid in _CASE_META_CACHE:
        return _CASE_META_CACHE[cid]

    tables = case["truth"]["tables"]
    pw, ph = 612.0, 792.0
    page_words: list = []
    pdf_path = core.DATA / "pdfs" / f"{case['doc']}.pdf"
    if pdf_path.is_file():
        with pymupdf.open(pdf_path) as doc:
            page = doc[case["page"] - 1]
            pw, ph = round(float(page.rect.width), 1), round(float(page.rect.height), 1)
            page_words = page.get_text("words")

    layout_tables = []
    schema_tables = []
    notes_bboxes = []
    for idx, tb in enumerate(tables, 1):
        rows = tb["rows"]
        ncols = max((len(r) for r in rows), default=0)
        row_ys, col_xs = _infer_table_grid(page_words, tb) if page_words else ([], [])
        layout_tables.append({
            "index": idx,
            "bbox": [round(float(v), 1) for v in tb["bbox"]],
            "method": tb["method"],
            "rows": len(rows),
            "cols": ncols,
            "row_ys": row_ys,
            "col_xs": col_xs,
        })

        # Captured notes bbox below table (if notes present)
        notes = tb.get("notes", "").strip()
        if notes and page_words:
            ntoks = set(core.tokens(notes))
            y_end = tb["bbox"][3]
            nw = [w for w in page_words if (w[1] + w[3]) / 2 > y_end - 2 and (w[1] + w[3]) / 2 < ph - 18
                  and any(t in ntoks for t in core.tokens(w[4]))]
            if nw:
                notes_bboxes.append({
                    "table": idx,
                    "bbox": [round(min(w[0] for w in nw), 1), round(min(w[1] for w in nw), 1),
                             round(max(w[2] for w in nw), 1), round(max(w[3] for w in nw), 1)],
                })

        # Schema inspection
        header = rows[0] if rows else []
        header_warning = ""
        if header:
            if any(re.search(r"\$\d|\d+%|\b(?:copay|copago)\b", cell, re.I) for cell in header):
                header_warning = "Row 0 contains currency/copay values — looks like data (headerless key–value table), so core.name_cells() skips Row 0."
            elif any(len(cell.strip()) > 55 for cell in header):
                header_warning = "Row 0 has long prose (>55 chars) — may be data rather than column headers."
            elif sum(1 for cell in header if cell.strip()) <= 1 and ncols >= 2:
                header_warning = "Row 0 has only 1 populated cell — looks like a section banner, not column headers."

        name_cols = {0} | {i for i, h in enumerate(header) if any(w in h.casefold() for w in core.NAME_WORDS)}
        data_rows = rows[1:] if len(rows) > 1 else []
        columns = []
        for ci in range(ncols):
            col_cells = [r[ci] for r in data_rows if ci < len(r)]
            non_empty = sum(1 for v in col_cells if v.strip())
            num_cells = sum(1 for v in col_cells if any(ch.isdigit() for ch in v))
            exact_graded = ci in name_cols
            columns.append({
                "index": ci,
                "header": header[ci].strip() if ci < len(header) else "",
                "exact_graded": exact_graded,
                "role": _infer_col_role(col_cells, exact_graded),
                "non_empty": non_empty,
                "numeric": num_cells,
            })

        section_rows = [r[0].strip() for r in data_rows if r and r[0].strip() and all(not c.strip() for c in r[1:])]
        schema_tables.append({
            "index": idx,
            "method": tb["method"],
            "rows": len(rows),
            "cols": ncols,
            "header_row": header,
            "header_warning": header_warning,
            "columns": columns,
            "section_rows": section_rows[:8],
            "section_row_count": len(section_rows),
            "notes_words": len(core.tokens(notes)) if notes else 0,
            "notes_preview": notes[:140] + ("…" if len(notes) > 140 else ""),
        })

    # Flag uncaptured text above/below tables as a quick layout diagnostic
    uncaptured_below = 0
    if tables and page_words and not any(tb.get("notes", "").strip() for tb in tables):
        max_y1 = max(tb["bbox"][3] for tb in tables)
        uncaptured_below = sum(
            1 for w in page_words
            if max_y1 + 4 < (w[1] + w[3]) / 2 < ph - 24 and not _PAGE_CODE_RE.match(w[4].strip())
        )

    meta = {
        "layout": {
            "page_width": pw,
            "page_height": ph,
            "tables": layout_tables,
            "notes_bboxes": notes_bboxes,
            "uncaptured_below_words": uncaptured_below,
        },
        "schema": schema_tables,
    }
    _CASE_META_CACHE[cid] = meta
    return meta


def vector_index() -> tuple[dict, dict]:
    """Load data/vector_pages.json (cached by mtime) and return (index, by_id)."""
    global _VECTOR_CACHE
    path = core.DATA / "vector_pages.json"
    if not path.is_file():
        return {"threshold": 1500, "total_pages": 0, "unique_docs": 0, "unique_groups": 0, "pages": []}, {}
    mtime = path.stat().st_mtime
    if _VECTOR_CACHE[0] != mtime:
        data = json.loads(path.read_text(encoding="utf-8"))
        by_id = {p["id"]: p for p in data.get("pages", [])}
        _VECTOR_CACHE = (mtime, data, by_id)
    return _VECTOR_CACHE[1], _VECTOR_CACHE[2]


def vector_state() -> dict:
    data, _ = vector_index()
    return {**data, "reviews": core.read_json("vector_reviews.json", {})}

# Models on Nous Portal that accept images; $ per million tokens, listed 2026-12-16.
PRICES = {"deepseek/deepseek-v4.1-flash": (0.106, 0.513),
          "deepseek/deepseek-v4.1-flash-1214": (0.15, 0.60)}

DEFAULT_HARNESS = {
    "model": "deepseek/deepseek-v4.1-flash", "dpi": core.DPI, "max_corrections": 0,
    "max_tokens": 16000, "temperature": 0, "reasoning_effort": "default",
    "text_layer": "off",  # "words": also give the model the PDF's own text, with positions
    "prompt": ("Transcribe every table on this page as HTML <table> elements. Keep every row and "
               "column in order, and copy all text and numbers exactly, including every drug name and "
               "header row. Then copy any notes, footnotes and legends printed directly below the table "
               "as <p> paragraphs. Leave out page numbers and form codes. Return only the HTML."),
}

# What the autotuner may change, and nothing else. It never touches the scorer, the cases,
# the judge or the budgets: a proposal outside this table is refused before any money is spent.
KNOBS = {
    "max_tokens": [16000, 24000, 32000],
    "reasoning_effort": ["default", "low", "medium", "high"],
    "text_layer": ["off", "words"],
    "max_corrections": [0, 1, 2],
    "dpi": [120, 150, 180],  # Nous shrinks >180 dpi to the same 991 image tokens
    "temperature": [0, 0.2, 0.5],
    "prompt": "text",
}


def valid_change(knob, value) -> bool:
    if knob not in KNOBS:
        return False
    if KNOBS[knob] == "text":
        return isinstance(value, str) and 40 <= len(value) <= 1500 and "table" in value.lower()
    return value in KNOBS[knob]


def exp_changes(exp: dict) -> dict:
    """Return {knob: value} for either a single-knob or coupled multi-knob experiment."""
    if isinstance(exp.get("changes"), dict):
        return exp["changes"]
    return {exp["knob"]: exp["value"]} if "knob" in exp else {}


def valid_changes(changes: dict) -> bool:
    return (isinstance(changes, dict) and 1 <= len(changes) <= 3
            and all(valid_change(k, v) for k, v in changes.items()))


# A phase can be approved only when the one before it is, and its own result is in.
PHASES = [
    ("1", "Scorer and frozen cases", "Every planted error is caught and every case agrees with itself."),
    ("2", "DeepSeek baseline", "Three dev runs give a noise band; tokens and cost are recorded."),
    ("3", "Lessons", "A lesson is kept only if dev improves by more than the noise."),
    ("4", "Autotune the harness", "One change per experiment; held-out test run once."),
    ("5", "Figures", "Same loop on EY, KFF and the other figure reports."),
]


def usage_totals() -> dict:
    """Token use so far, kept apart for tables and figures."""
    totals = {kind: {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
              for kind in ("tables", "figures")}
    log = core.DATA / "usage.jsonl"
    for line in log.read_text().splitlines() if log.is_file() else []:
        row = json.loads(line)
        total = totals[row["kind"]]
        total["calls"] += 1
        for key in ("input_tokens", "output_tokens", "cost_usd"):
            total[key] += row[key]
    return totals


def review_progress(cases: list, reviews: dict) -> dict:
    return {status: sum(1 for c in cases if reviews.get(c["id"], {}).get("status") == status)
            for status in ("approved", "rejected")}


def phase_rows() -> list:
    cases = core.read_json("cases.json", {}).get("cases", [])
    test = core.read_json("selftest.json", None)
    approvals = core.read_json("phases.json", {})
    rows = []
    for number, name, gate in PHASES:
        result, ready = "Not started", False
        if number == "1" and test:
            planted = sum(v["planted"] for v in test["caught"].values())
            found = sum(v["detected"] for v in test["caught"].values())
            done = review_progress(cases, core.read_json("reviews.json", {}))
            result = (f"{found}/{planted} planted errors caught; {test['consistent_cases']}/{test['cases']} "
                      f"cases consistent; {done['approved']} approved, {done['rejected']} rejected by you")
            ready = found == planted and test["consistent_cases"] == test["cases"]
        if number == "2":
            runs = core.read_json("runs.json", [])
            baselines = [r for r in runs if r["label"] == "baseline"]
            if baselines:
                result = "Dev pages passed per run: " + ", ".join(f"{r['passed']}/{r['pages']}" for r in baselines)
                ready = len(baselines) >= 3
            elif runs:
                result = f"Pilot: {runs[-1]['passed']}/{runs[-1]['pages']} pages passed; baseline not run"
        if number == "4":
            experiments = core.read_json("experiments.json", [])
            counts = {k: sum(1 for e in experiments if e["status"] == k)
                      for k in ("proposed", "kept", "rejected", "inconclusive", "refused")}
            result = ", ".join(f"{n} {k}" for k, n in counts.items() if n) or "No experiments yet"
            final = core.read_json("final.json", None)
            if final:
                result += f"; final test done: {final['tuned']['test']['passed']}/{final['tuned']['test']['pages']} test pages"
            ready = bool(final)
        if number == "3":
            lessons = [l for l in core.read_json("lessons.json", []) if not l.get("retired_at")]
            counts = {k: sum(1 for l in lessons if l.get("status") == k) for k in ("untested", "kept", "rejected", "inconclusive")}
            tested = counts["kept"] + counts["rejected"] + counts["inconclusive"]
            result = ", ".join(f"{n} {k}" for k, n in counts.items() if n) or "No lessons yet"
            ready = counts["kept"] >= 1 and tested >= 2
        rows.append({"id": number, "name": name, "gate": gate, "result": result, "ready": ready,
                     "approved_at": approvals.get(number)})
    return rows


def latest_results() -> dict:
    """The newest model result for each case, with the run it came from."""
    found = {}
    for run in core.read_json("runs.json", []):
        for result in run["results"]:
            if "error" not in result:
                found[result["id"]] = {**result, "run": run["run"], "label": run.get("label", ""), "model": run["model"]}
    return found


def case_runs(case_id: str) -> list[dict]:
    """All recorded runs for a case, newest first."""
    found = []
    for run in core.read_json("runs.json", []):
        for result in run["results"]:
            if result.get("id") == case_id and "error" not in result:
                found.append({**result, "run": run["run"], "label": run.get("label", ""), "model": run["model"]})
    return list(reversed(found))


def annotate_errors(truth: dict, candidate_html: str) -> dict:
    """Highlight exact scorer failures in yellow inside candidate_html and return structured error items."""
    res = core.score(truth, candidate_html)
    if res["passed"]:
        return {"annotated_html": candidate_html, "errors": [], "score": res}

    parser = core.TableParser()
    parser.feed(candidate_html)

    notes = " ".join(table.get("notes", "") for table in truth["tables"]).strip()
    want_words = collections.Counter(t for table in truth["tables"] for w in table["words"] for t in core.tokens(w))
    want_words += collections.Counter(core.tokens(notes))
    got_words = collections.Counter(core.tokens(" ".join(parser.text)))

    want_nums = collections.Counter({t: n for t, n in want_words.items() if core.has_digit(t)})
    got_nums = collections.Counter({t: n for t, n in got_words.items() if core.has_digit(t)})
    missing_nums = want_nums - got_nums
    extra_nums = got_nums - want_nums
    missing_words = want_words - got_words
    extra_words = got_words - want_words

    # Row matching identical to core.score()
    out_rows = [collections.Counter(t for cell in row for t in core.tokens(cell)) for row in parser.rows]
    out_numbers = [[t for cell in row for t in core.tokens(cell) if core.has_digit(t)] for row in parser.rows]
    used: set[int] = set()
    positions: list[int] = []
    dropped_rows: list[list[str]] = []
    for table in truth["tables"]:
        for row in table["rows"]:
            expect = collections.Counter(t for cell in row for t in core.tokens(cell))
            if sum(expect.values()) < 2:
                continue
            numbers = [t for cell in row for t in core.tokens(cell) if core.has_digit(t)]
            found_match = False
            for index, found in enumerate(out_rows):
                if index in used:
                    continue
                remaining = iter(out_numbers[index])
                if all(n in remaining for n in numbers) and sum((expect & found).values()) >= 0.9 * sum(expect.values()):
                    used.add(index)
                    positions.append(index)
                    found_match = True
                    break
            if not found_match:
                dropped_rows.append(row)

    # Identify out-of-order matched rows (outside longest increasing subsequence)
    out_of_order_rows: set[int] = set()
    if positions and res["row_order"] < 1:
        tails: list[int] = []
        tail_idx: list[int] = []
        prev_idx = [-1] * len(positions)
        for i, val in enumerate(positions):
            slot = bisect.bisect_left(tails, val)
            if slot == len(tails):
                tails.append(val)
                tail_idx.append(i)
            else:
                tails[slot] = val
                tail_idx[slot] = i
            if slot > 0:
                prev_idx[i] = tail_idx[slot - 1]
        lis_set: set[int] = set()
        k = tail_idx[-1]
        while k != -1:
            lis_set.add(positions[k])
            k = prev_idx[k]
        out_of_order_rows = {p for p in positions if p not in lis_set}

    unmatched_out_rows = {i for i, cnt in enumerate(out_rows) if i not in used and sum(cnt.values()) >= 2}

    # Exact name-cell mismatch detection identical to core.score()
    expected_name_strs = [cell for table in truth["tables"] for cell in core.name_cells(table["rows"]) if core.tokens(cell)]
    expected_name_by_tok: dict[tuple[str, ...], str] = {}
    expected_name_counts: collections.Counter[tuple[str, ...]] = collections.Counter()
    for cell in expected_name_strs:
        key = tuple(core.tokens(cell))
        expected_name_counts[key] += 1
        expected_name_by_tok.setdefault(key, cell)

    spoken_counts = collections.Counter(tuple(core.tokens(cell)) for row in parser.rows for cell in row if core.tokens(cell))
    missing_name_counts = expected_name_counts - spoken_counts
    missing_name_texts = [expected_name_by_tok[k] for k, n in missing_name_counts.items() for _ in range(n)]

    # Determine which output (row_idx, col_idx) cells are bad name cells or bad number/word cells
    bad_cells: dict[tuple[int, int], list[str]] = collections.defaultdict(list)
    # Find name columns from output header row (or fallback col 0)
    out_name_cols = {0}
    if parser.rows:
        out_name_cols |= {i for i, h in enumerate(parser.rows[0]) if any(w in h.casefold() for w in core.NAME_WORDS)}
    extra_num_set = set(extra_nums.keys())
    extra_word_set = set(extra_words.keys()) if res["word_precision"] < 0.98 else set()
    missing_name_pool = list(missing_name_texts)
    name_typos: list[str] = []

    for r_idx, row in enumerate(parser.rows):
        for c_idx, cell in enumerate(row):
            toks = core.tokens(cell)
            if not toks:
                continue
            key = tuple(toks)
            if r_idx > 0 and c_idx in out_name_cols and res["name_accuracy"] < 1 and key not in expected_name_counts:
                best = difflib.get_close_matches(cell, missing_name_pool, n=1, cutoff=0.45)
                if best:
                    bad_cells[(r_idx, c_idx)].append(f"expected: {best[0]}")
                    name_typos.append(f'Name mismatch: "{cell}" (expected "{best[0]}")')
                    missing_name_pool.remove(best[0])
                elif r_idx in unmatched_out_rows:
                    bad_cells[(r_idx, c_idx)].append("name not in answer key")
            bad_nums = [t for t in toks if core.has_digit(t) and t in extra_num_set]
            if bad_nums:
                bad_cells[(r_idx, c_idx)].append("unexpected number: " + ", ".join(dict.fromkeys(bad_nums)))
            elif extra_word_set and any(t in extra_word_set for t in toks):
                bad_ws = [t for t in toks if t in extra_word_set][:4]
                bad_cells[(r_idx, c_idx)].append("extra text: " + ", ".join(dict.fromkeys(bad_ws)))

    # Missing footnotes
    note_words = collections.Counter(core.tokens(notes))
    outside_words = collections.Counter(core.tokens(" ".join(parser.outside)))
    missing_note_words = note_words - outside_words if res["note_recall"] < 0.9 else collections.Counter()

    # Build concise human-readable error list
    errors: list[str] = []
    if res["number_recall"] < 1 and missing_nums:
        errors.append("Missing numbers: " + ", ".join(f"{k} (×{v})" if v > 1 else k for k, v in list(missing_nums.items())[:12]))
    if res["number_precision"] < 1 and extra_nums:
        errors.append("Extra/wrong numbers: " + ", ".join(f"{k} (×{v})" if v > 1 else k for k, v in list(extra_nums.items())[:12]))
    errors.extend(name_typos[:8])
    if res["name_accuracy"] < 1 and not name_typos and missing_name_texts:
        errors.append("Missing exact names: " + "; ".join(missing_name_texts[:6]))
    if dropped_rows:
        errors.append(f"{len(dropped_rows)} truth row(s) missing or altered")
    if out_of_order_rows:
        errors.append(f"{len(out_of_order_rows)} matched row(s) out of reading order")
    if res["word_recall"] < 0.98 and missing_words:
        errors.append("Missing words: " + ", ".join(list(missing_words.keys())[:12]))
    if res["word_precision"] < 0.98 and extra_words:
        errors.append("Extra words: " + ", ".join(list(extra_words.keys())[:12]))
    if missing_note_words:
        errors.append("Missing footnote words outside table: " + ", ".join(list(missing_note_words.keys())[:12]))

    # Re-emit HTML with yellow highlights on bad rows, bad cells, and offending tokens
    mark_tokens = extra_num_set | extra_word_set
    mark_re = re.compile(
        r"(" + "|".join(re.escape(t) for t in sorted(mark_tokens, key=len, reverse=True)[:80]) + r")",
        re.IGNORECASE,
    ) if mark_tokens else None

    class Highlighter(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=False)
            self.out: list[str] = []
            self.row_idx = -1
            self.col_idx = -1
            self.in_cell = False
            self.cell_notes: list[str] = []
            self.hidden = 0

        def _attrs(self, attrs: list[tuple[str, str | None]], extra_class: str = "", title: str = "") -> str:
            out_attrs = []
            merged_class = False
            for k, v in attrs:
                if k == "class" and extra_class:
                    out_attrs.append(f'class="{html_lib.escape((v or "") + " " + extra_class, quote=True).strip()}"')
                    merged_class = True
                elif v is None:
                    out_attrs.append(k)
                else:
                    out_attrs.append(f'{k}="{html_lib.escape(v, quote=True)}"')
            if extra_class and not merged_class:
                out_attrs.append(f'class="{extra_class}"')
            if title:
                out_attrs.append(f'title="{html_lib.escape(title, quote=True)}"')
            return (" " + " ".join(out_attrs)) if out_attrs else ""

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            low = tag.lower()
            if low in {"style", "script", "title", "head"}:
                self.hidden += 1
            extra_cls = ""
            title = ""
            if low == "tr":
                self.row_idx += 1
                self.col_idx = -1
                if self.row_idx in unmatched_out_rows:
                    extra_cls = "rsi-err-row"
                    title = "Unmatched / altered row"
                elif self.row_idx in out_of_order_rows:
                    extra_cls = "rsi-err-row"
                    title = "Row out of reading order"
            elif low in {"td", "th"} and self.row_idx >= 0:
                self.col_idx += 1
                self.in_cell = True
                self.cell_notes = bad_cells.get((self.row_idx, self.col_idx), [])
                if self.cell_notes:
                    extra_cls = "rsi-err-cell"
                    title = " · ".join(self.cell_notes)
            self.out.append(f"<{tag}{self._attrs(attrs, extra_cls, title)}>")

        def handle_endtag(self, tag: str) -> None:
            low = tag.lower()
            if low in {"style", "script", "title", "head"}:
                self.hidden = max(0, self.hidden - 1)
            if low in {"td", "th"} and self.in_cell:
                if self.cell_notes:
                    note_txt = html_lib.escape(" · ".join(self.cell_notes))
                    self.out.append(f'<div class="rsi-tip">{note_txt}</div>')
                self.in_cell = False
                self.cell_notes = []
            self.out.append(f"</{tag}>")

        def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            self.out.append(f"<{tag}{self._attrs(attrs)}/>")

        def handle_data(self, data: str) -> None:
            if not self.hidden and mark_re and data.strip() and (self.in_cell or extra_word_set):
                def repl(m: re.Match) -> str:
                    return f'<mark class="rsi-mark">{m.group(0)}</mark>'
                self.out.append(mark_re.sub(repl, data))
            else:
                self.out.append(data)

        def handle_entityref(self, name: str) -> None:
            self.out.append(f"&{name};")

        def handle_charref(self, name: str) -> None:
            self.out.append(f"&#{name};")

    hl = Highlighter()
    hl.feed(candidate_html)
    annotated = "".join(hl.out)

    # Append bright yellow callout box for omitted rows, numbers, or footnotes
    missing_blocks: list[str] = []
    if dropped_rows:
        row_items = "".join(
            "<li>" + html_lib.escape(" | ".join(c for c in r if c.strip())) + "</li>"
            for r in dropped_rows[:10]
        )
        more = f"<li>…and {len(dropped_rows) - 10} more</li>" if len(dropped_rows) > 10 else ""
        missing_blocks.append(f"<div><b>Missing or altered truth rows ({len(dropped_rows)}):</b><ul>{row_items}{more}</ul></div>")
    if missing_nums:
        missing_blocks.append(
            "<div><b>Missing numbers:</b> "
            + html_lib.escape(", ".join(f"{k} (×{v})" if v > 1 else k for k, v in list(missing_nums.items())[:20]))
            + "</div>"
        )
    if missing_note_words:
        missing_blocks.append(
            "<div><b>Missing footnote / legend below table:</b> " + html_lib.escape(notes[:500]) + "</div>"
        )
    if missing_blocks:
        annotated += '<div class="rsi-missing">' + "".join(missing_blocks) + "</div>"

    return {"annotated_html": annotated, "errors": errors, "score": res}


def state() -> dict:
    data = core.read_json("cases.json", {"cases": [], "group": core.GROUP})
    reviews = core.read_json("reviews.json", {})
    # A judge's verdict counts only while the answer it looked at is unchanged.
    checks = core.read_json("checks.json", {})
    results = latest_results()
    # Pages drawn for human review before any model results were read.
    drawn = core.read_json("review_sample.json", {})
    why = {i: name for name, key in (("one per document", "stratified"), ("random audit", "audit"),
                                     ("all test pages", "census_test")) for i in drawn.get(key, [])}
    # Pages DeepSeek fails are more likely to have a wrong answer key, so they join the sample.
    baselines = [r for r in core.read_json("runs.json", []) if r["label"] == "baseline"]
    failed = {}
    for run in baselines:
        for result in run["results"]:
            if not result.get("passed"):
                failed[result["id"]] = failed.get(result["id"], 0) + 1
    for case_id, times in failed.items():
        note = f"DeepSeek failed {times} of {len(baselines)} runs"
        why[case_id] = f"{why[case_id]}; {note}" if case_id in why else note
    keys = {c["id"]: core.hashlib.sha256(json.dumps([t["rows"] for t in c["truth"]["tables"]]).encode()).hexdigest()
            for c in data["cases"]}
    return {
        "group": data["group"], "frozen_at": data.get("frozen_at"),
        "cases": [{**{k: c[k] for k in ("id", "doc", "page", "split", "family")},
                   "group": c.get("group", core.GROUP),
                   "expanded": idx >= 43,
                   "tables": len(c["truth"]["tables"]),
                   "rows": sum(len(t["rows"]) for t in c["truth"]["tables"]),
                   "has_notes": any(bool(t.get("notes", "").strip()) for t in c["truth"]["tables"]),
                   "method": c["truth"]["tables"][0]["method"],
                   "review": reviews.get(c["id"], {}).get("status"), "sample": why.get(c["id"]),
                   "cutoff": results.get(c["id"], {}).get("finish") == "length",
                   "judge": checks[c["id"]] if checks.get(c["id"], {}).get("key") == keys[c["id"]] else None}
                  for idx, c in enumerate(data["cases"])],
        "selftest": core.read_json("selftest.json", None),
        "results": latest_results(),
        "figures": core.read_json("figures.json", []),
        "lessons": core.read_json("lessons.json", []),
        "harness": {**DEFAULT_HARNESS, **core.read_json("harness.json", {})},
        "experiments": core.read_json("experiments.json", []), "final": core.read_json("final.json", None),
        "knobs": KNOBS,
        "prices": PRICES, "phases": phase_rows(), "usage": usage_totals(),
        "vector_count": vector_index()[0].get("total_pages", 0),
        "vector_docs": vector_index()[0].get("unique_docs", 0),
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def send(self, body: bytes, content_type: str, status: int = 200, extra_headers: dict[str, str] | None = None) -> None:
        print(f"{self.command} {self.path} [{self.headers.get('Host', '')}] -> {status} ({content_type}, {len(body)}B)", flush=True)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, value, status: int = 200) -> None:
        self.send(json.dumps(value).encode(), "application/json", status)

    def file(self, path: Path) -> None:
        self.send(path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")

    def send_pdf(self, path: Path) -> None:
        safe_name = path.name.replace('"', "")
        self.send(path.read_bytes(), "application/pdf", extra_headers={"Content-Disposition": f'inline; filename="{safe_name}"'})

    def local(self) -> bool:
        """Refuse other host names, so a web page cannot reach this server by DNS tricks."""
        return self.headers.get("Host", "").split(":")[0] in {"127.0.0.1", "localhost"}

    def do_GET(self) -> None:
        if not self.local():
            return self.send_json({"error": "local requests only"}, 403)
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        cases = {c["id"]: c for c in core.read_json("cases.json", {"cases": []})["cases"]}
        figures = {f["name"]: f for f in core.read_json("figures.json", [])}
        try:
            if url.path == "/api/state":
                return self.send_json(state())
            if url.path == "/api/history":
                return self.send_json(core.read_json("history.json", []))
            if url.path == "/api/case":
                case = cases[query["id"]]
                return self.send_json({**case, **case_layout_and_schema(case)})
            if url.path == "/api/page.png":
                return self.file(core.DATA / "pages" / f"{cases[query['id']]['id']}.png")
            if url.path == "/api/case.pdf":
                return self.send_pdf(core.DATA / "pdfs" / f"{cases[query['id']]['doc']}.pdf")
            if url.path == "/api/candidate":
                case = cases[query["id"]]
                runs_for_case = case_runs(case["id"])
                if not runs_for_case:
                    raise KeyError(case["id"])
                wanted_run = query.get("run")
                result = next((r for r in runs_for_case if r["run"] == wanted_run), runs_for_case[0])
                output = core.DATA / "runs" / result["run"] / f"{result['id']}.html"
                raw_html = output.read_text(encoding="utf-8") if output.is_file() else ""
                ann = annotate_errors(case["truth"], raw_html) if raw_html and result.get("finish") != "length" else {
                    "annotated_html": raw_html, "errors": [], "score": None,
                }
                return self.send_json({
                    "id": result["id"],
                    "run": result["run"],
                    "label": result.get("label", ""),
                    "result": result,
                    "runs": [{"run": r["run"], "label": r.get("label", ""), "passed": r.get("passed", False), "finish": r.get("finish", "")} for r in runs_for_case],
                    "html": raw_html,
                    "annotated_html": ann["annotated_html"],
                    "errors": ann["errors"],
                })
            if url.path == "/api/figure.png":
                doc = figures[query["doc"]]
                page = min(max(int(query["page"]), 1), doc["pages"])
                image = core.DATA / "figure-pages" / f"{doc['name']}-{page:03d}.png"
                if not image.is_file():
                    core.render_page(core.DATA / "figures" / f"{doc['name']}.pdf", page, image, 110)
                return self.file(image)
            if url.path == "/api/figure.pdf":
                doc = figures[query["doc"]]
                return self.send_pdf(core.DATA / "figures" / f"{doc['name']}.pdf")
            if url.path == "/api/vectors":
                return self.send_json(vector_state())
            if url.path == "/api/vector.png":
                _, by_id = vector_index()
                item = by_id[query["id"]]
                pdf_path = (CORPUS_ROOT / item["rel_path"]).resolve()
                if not pdf_path.is_relative_to(CORPUS_ROOT) or not pdf_path.is_file():
                    raise FileNotFoundError(item["rel_path"])
                image = core.DATA / "vector-pages" / f"{item['id']}.png"
                if not image.is_file():
                    core.render_page(pdf_path, int(item["page"]), image, 120)
                return self.file(image)
            if url.path == "/api/vector.pdf":
                _, by_id = vector_index()
                item = by_id[query["id"]]
                pdf_path = (CORPUS_ROOT / item["rel_path"]).resolve()
                if not pdf_path.is_relative_to(CORPUS_ROOT) or not pdf_path.is_file():
                    raise FileNotFoundError(item["rel_path"])
                return self.send_pdf(pdf_path)
            target = (DIST / url.path.lstrip("/")).resolve()
            if url.path != "/" and target.is_relative_to(DIST) and target.is_file():
                return self.file(target)
            return self.file(DIST / "index.html")
        except (KeyError, ValueError, FileNotFoundError):
            return self.send_json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        # A JSON content type forces a CORS preflight, which this server never grants.
        if not self.local() or self.headers.get("Content-Type") != "application/json":
            return self.send_json({"error": "local JSON requests only"}, 403)
        try:
            body = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 100_000)))
            if self.path == "/api/review":
                reviews = core.read_json("reviews.json", {})
                status = body.get("status", "")
                assert status in {"", "approved", "rejected"}
                if status:
                    reviews[body["id"]] = {"status": status, "at": core.now()}
                else:
                    reviews.pop(body["id"], None)
                core.write_json("reviews.json", reviews)
            elif self.path == "/api/lessons":
                lessons = core.read_json("lessons.json", [])
                if body.get("decide_experiment"):  # same for a harness change
                    assert body["verdict"] in {"kept", "rejected"}
                    experiments = core.read_json("experiments.json", [])
                    for exp in experiments:
                        if exp["id"] == body["decide_experiment"] and exp.get("experiment"):
                            exp["status"] = body["verdict"]
                            exp["decided_by_you_at"] = core.now()
                            if body["verdict"] == "kept":
                                core.write_json("harness.json", {**DEFAULT_HARNESS, **core.read_json("harness.json", {}), **exp_changes(exp)})
                                core.write_json("reference.json", {"label": exp["experiment"]["label"]})
                    core.write_json("experiments.json", experiments)
                elif body.get("decide"):  # a person settles a lesson the numbers could not
                    assert body["verdict"] in {"kept", "rejected"}
                    for lesson in lessons:
                        if lesson["id"] == body["decide"] and lesson.get("experiment"):
                            lesson["status"] = body["verdict"]
                            lesson["decided_by_you_at"] = core.now()
                            if body["verdict"] == "kept":
                                core.write_json("reference.json", {"label": lesson["experiment"]["label"]})
                elif body.get("retire"):
                    for lesson in lessons:
                        if lesson["id"] == body["retire"]:
                            lesson["retired_at"] = core.now()
                else:
                    assert body["text"].strip()
                    lessons.append({"id": uuid.uuid4().hex[:8], "scope": body.get("scope", "tables"),
                                    "text": body["text"].strip()[:500], "status": "untested",
                                    "added_at": core.now()})
                core.write_json("lessons.json", lessons)
            elif self.path == "/api/harness":
                harness = {**DEFAULT_HARNESS, "model": body["model"], "dpi": int(body["dpi"]),
                           "max_corrections": int(body["max_corrections"]),
                           "prompt": str(body["prompt"])[:4000],
                           "max_tokens": int(body.get("max_tokens", 16000)),
                           "temperature": float(body.get("temperature", 0)),
                           "reasoning_effort": str(body.get("reasoning_effort", "default")),
                           "text_layer": str(body.get("text_layer", "off"))}
                assert harness["text_layer"] in KNOBS["text_layer"]
                assert harness["model"] in PRICES and 72 <= harness["dpi"] <= 300
                assert 0 <= harness["max_corrections"] <= 3
                assert 1000 <= harness["max_tokens"] <= 64000 and 0 <= harness["temperature"] <= 1
                assert harness["reasoning_effort"] in KNOBS["reasoning_effort"]
                core.write_json("harness.json", harness)
            elif self.path == "/api/vector-review":
                _, by_id = vector_index()
                vid = body["id"]
                assert vid in by_id
                status = body.get("status", "")
                assert status in {"", "quarantine", "figure", "table-ok"}
                reviews = core.read_json("vector_reviews.json", {})
                if status:
                    reviews[vid] = {"status": status, "at": core.now()}
                else:
                    reviews.pop(vid, None)
                core.write_json("vector_reviews.json", reviews)
                return self.send_json(vector_state())
            elif self.path == "/api/approve":
                rows = phase_rows()
                index = next(i for i, row in enumerate(rows) if row["id"] == body["phase"])
                assert rows[index]["ready"] and all(row["approved_at"] for row in rows[:index])
                approvals = core.read_json("phases.json", {})
                approvals[body["phase"]] = core.now()
                core.write_json("phases.json", approvals)
            else:
                return self.send_json({"error": "not found"}, 404)
        except (AssertionError, KeyError, ValueError, StopIteration):
            return self.send_json({"error": "rejected"}, 400)
        return self.send_json(state())


if __name__ == "__main__":
    print(f"http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
