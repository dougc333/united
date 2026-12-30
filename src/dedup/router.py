#!/usr/bin/env python3
"""Step 1 (Phase R0) — Deduplicated Unique-Page Stream & Fast PyMuPDF Stage 1 Router.

Self-contained: no imports from the other scripts. Used by temporal/step1_united_activities.py.
Reads:
  - /Users/dc/united/dedup/page_dedup.db
  - /Users/dc/united/dedup/exact_page_reviews.json
  - /Users/dc/united/table-extraction/docling/*/*/{tables.json,layout.json}
Writes:
  - /Users/dc/united/rsi/data/corpus.db
  - /Users/dc/united/rsi/data/chunks/manifest-*.json
  - /Users/dc/united/rsi/data/step1_united_summary.json

CLI:
  bin/py src/dedup/router.py run [--workers 8] [--limit 0] [--force]
  bin/py src/dedup/router.py report
  bin/py src/dedup/router.py selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import time
from datetime import datetime, timezone
from multiprocessing import Pool
from pathlib import Path
from typing import Callable

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "rsi" / "data"  # not in git; the other scripts read corpus.db here
CHUNKS_DIR = DATA_DIR / "chunks"
CORPUS_DB = DATA_DIR / "corpus.db"
SUMMARY_JSON = DATA_DIR / "step1_united_summary.json"

PAGE_DEDUP_DB = ROOT / "dedup" / "page_dedup.db"
EXACT_PAGE_REVIEWS = ROOT / "dedup" / "exact_page_reviews.json"
DOCLING_DIR = ROOT / "table-extraction" / "docling"

ROUTER_VERSION = "r0_v1"
VECTOR_BOMB_LIMIT = 1500
MARGIN_FRAC = 0.08
CAPTION_RE = re.compile(r"\b(?:table|figure|exhibit|chart|cuadro|tabla|figura)\s*(?:\d+|[A-Z]\b|[:.\-])", re.I)
DIGIT_RE = re.compile(r"\d")
FORM_CUE_RE = re.compile(r"(?:_{4,}|\[\s*\]|\(\s*\)|signature|date\s+of\s+birth|member\s+id|zip\s+code)", re.I)

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 30000;

CREATE TABLE IF NOT EXISTS documents (
    doc_id               INTEGER PRIMARY KEY,
    rel_path             TEXT NOT NULL UNIQUE,
    file_size            INTEGER NOT NULL,
    mtime_ns             INTEGER NOT NULL,
    page_count           INTEGER NOT NULL,
    error                TEXT,
    whole_doc_seq_hash   TEXT,
    dup_cluster_id       INTEGER,
    is_canonical_doc     INTEGER NOT NULL DEFAULT 1,
    scanned_at           TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_docs_canonical ON documents(is_canonical_doc);
CREATE INDEX IF NOT EXISTS idx_docs_seq_hash  ON documents(whole_doc_seq_hash);

CREATE TABLE IF NOT EXISTS page_occurrences (
    doc_id               INTEGER NOT NULL,
    page_num             INTEGER NOT NULL,
    kind                 TEXT NOT NULL,
    exact_hash           TEXT,
    body_hash            TEXT,
    dedup_key            TEXT,
    is_canonical_page    INTEGER NOT NULL DEFAULT 0,
    canonical_doc_id     INTEGER,
    canonical_page_num   INTEGER,
    PRIMARY KEY (doc_id, page_num)
);

CREATE INDEX IF NOT EXISTS idx_occ_dedup_key ON page_occurrences(dedup_key) WHERE dedup_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_occ_canon     ON page_occurrences(is_canonical_page) WHERE is_canonical_page = 1;

CREATE TABLE IF NOT EXISTS canonical_pages (
    dedup_key                 TEXT PRIMARY KEY,
    doc_id                    INTEGER NOT NULL,
    page_num                  INTEGER NOT NULL,
    rel_path                  TEXT NOT NULL,
    kind                      TEXT NOT NULL,
    occurrence_count          INTEGER NOT NULL,
    doc_count                 INTEGER NOT NULL,
    source_mtime_ns           INTEGER NOT NULL,
    scanned_mtime_ns          INTEGER,
    width                     REAL,
    height                    REAL,
    rotation                  INTEGER,
    word_count                INTEGER,
    num_count                 INTEGER,
    has_text                  INTEGER,
    widget_count              INTEGER,
    img_count                 INTEGER,
    img_ratio                 REAL,
    geha_img_count            INTEGER,
    cdrawings                 INTEGER,
    is_vector_bomb            INTEGER,
    n_rect                    INTEGER,
    n_line                    INTEGER,
    n_hlines                  INTEGER,
    n_curve                   INTEGER,
    n_fills                   INTEGER,
    draw_frac                 REAL,
    aligned_table_rows        INTEGER,
    col_peaks                 INTEGER,
    form_cue                  INTEGER,
    caption_cue               INTEGER,
    prefilter_state           TEXT,
    prefilter_reason          TEXT,
    structural_stratum        TEXT,
    route_category            TEXT,
    is_blank_form             INTEGER NOT NULL DEFAULT 0,
    has_kff_ey_figure         INTEGER NOT NULL DEFAULT 0,
    has_precomputed_docling   INTEGER NOT NULL DEFAULT 0,
    docling_table_count       INTEGER NOT NULL DEFAULT 0,
    scan_error                TEXT,
    scanned_at                TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_canon_doc_page ON canonical_pages(doc_id, page_num);
CREATE INDEX IF NOT EXISTS idx_canon_prefilter       ON canonical_pages(prefilter_state, cdrawings);
CREATE INDEX IF NOT EXISTS idx_canon_stratum         ON canonical_pages(structural_stratum);
CREATE INDEX IF NOT EXISTS idx_canon_pending         ON canonical_pages(scanned_mtime_ns, source_mtime_ns);

CREATE TABLE IF NOT EXISTS docling_runs (
    rel_path             TEXT PRIMARY KEY,
    run_dir              TEXT NOT NULL,
    page_start           INTEGER,
    page_end             INTEGER,
    is_full_range        INTEGER NOT NULL,
    table_count          INTEGER NOT NULL,
    error_count          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS document_routes (
    doc_id               INTEGER PRIMARY KEY,
    router_version       TEXT NOT NULL,
    is_canonical_doc     INTEGER NOT NULL,
    page_count           INTEGER NOT NULL,
    unique_canon_pages   INTEGER NOT NULL,
    shared_dup_pages     INTEGER NOT NULL,
    blank_pages          INTEGER NOT NULL,
    clear_prose_pages    INTEGER NOT NULL,
    clear_scan_pages     INTEGER NOT NULL,
    clear_decor_pages    INTEGER NOT NULL,
    clear_forward_pages  INTEGER NOT NULL,
    indecisive_pages     INTEGER NOT NULL,
    table_candidate_pages INTEGER NOT NULL,
    form_pages           INTEGER NOT NULL,
    chart_candidate_pages INTEGER NOT NULL,
    vector_bomb_pages    INTEGER NOT NULL,
    doc_profile          TEXT NOT NULL,
    routed_at            TEXT NOT NULL
);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _atomic_write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def open_corpus_db(db_path: Path = CORPUS_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    conn.executescript(SCHEMA_SQL)
    existing_cols = {r[1] for r in conn.execute("PRAGMA table_info(canonical_pages)").fetchall()}
    migrations = (
        ("route_category", "TEXT"),
        ("is_blank_form", "INTEGER NOT NULL DEFAULT 0"),
        ("has_kff_ey_figure", "INTEGER NOT NULL DEFAULT 0"),
    )
    for col, col_type in migrations:
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE canonical_pages ADD COLUMN {col} {col_type}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_canon_route_cat ON canonical_pages(route_category)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_canon_kff_ey ON canonical_pages(has_kff_ey_figure) WHERE has_kff_ey_figure = 1")
    return conn


def apply_5_category_routing(conn: sqlite3.Connection) -> None:
    """Fast SQL assignment of the 5 route_category lanes + independent multi-label flags.

    Priority order ensures KFF/EY chart pages (pie charts, histograms, bar charts with
    annotated text) are never swallowed into native_tables, and blank forms are skipped
    at the page level rather than dropping mixed brochures.
    """
    is_provider_dir = (
        "(LOWER(rel_path) LIKE '%provider%director%' OR LOWER(rel_path) LIKE '%/providerdirectory/%' "
        "OR LOWER(rel_path) LIKE '%/findaprovider/%' OR LOWER(rel_path) LIKE '%/ca-pd/%')"
    )
    with conn:
        conn.execute(
            f"""
            UPDATE canonical_pages SET
                is_blank_form = CASE
                    WHEN COALESCE(widget_count, 0) >= 2
                      OR (COALESCE(widget_count, 0) = 1 AND COALESCE(form_cue, 0) = 1)
                      OR (COALESCE(form_cue, 0) = 1 AND COALESCE(n_rect, 0) >= 8 AND COALESCE(aligned_table_rows, 0) < 3)
                    THEN 1 ELSE 0
                END,
                has_kff_ey_figure = CASE
                    WHEN NOT {is_provider_dir}
                     AND COALESCE(is_vector_bomb, 0) = 0
                     AND COALESCE(widget_count, 0) < 2
                     AND (
                          (COALESCE(caption_cue, 0) = 1 AND (COALESCE(n_curve, 0) >= 20 OR COALESCE(geha_img_count, 0) >= 1))
                       OR (COALESCE(geha_img_count, 0) >= 1 AND COALESCE(word_count, 0) >= 15 AND (COALESCE(caption_cue, 0) = 1 OR COALESCE(num_count, 0) >= 5))
                       OR (COALESCE(n_curve, 0) >= 50 AND COALESCE(n_fills, 0) >= 3 AND COALESCE(draw_frac, 0) >= 0.10 AND COALESCE(num_count, 0) >= 3)
                     )
                    THEN 1 ELSE 0
                END
            WHERE prefilter_state IS NOT NULL
            """
        )
        conn.execute(
            f"""
            UPDATE canonical_pages SET
                route_category = CASE
                    WHEN {is_provider_dir} THEN 'provider_directory'
                    WHEN kind = 'image_only' AND (prefilter_state = 'clear_scan' OR COALESCE(img_ratio, 0) >= 0.45) THEN 'raster_scans'
                    WHEN prefilter_state = 'clear_scan' THEN 'raster_scans'
                    WHEN is_blank_form = 1 THEN 'prose_or_skip'
                    WHEN has_kff_ey_figure = 1 THEN 'kff_ey_figures'
                    WHEN prefilter_state IN ('clear_prose', 'clear_decor') OR COALESCE(is_vector_bomb, 0) = 1 THEN 'prose_or_skip'
                    ELSE 'native_tables'
                END
            WHERE prefilter_state IS NOT NULL
            """
        )


def _load_disapproved_exact_hashes() -> set[str]:
    if not EXACT_PAGE_REVIEWS.is_file():
        return set()
    try:
        raw = json.loads(EXACT_PAGE_REVIEWS.read_text(encoding="utf-8"))
    except Exception:
        return set()
    out: set[str] = set()
    for key, val in raw.items():
        if key.startswith("_"):
            continue
        status = val.get("status") if isinstance(val, dict) else val
        if str(status).lower() == "disapproved":
            out.add(key)
    return out


def sync_dedup_stream(
    force: bool = False,
    limit: int = 0,
    per_chunk: int = 30,
    db_path: Path = CORPUS_DB,
) -> dict:
    """Ingest dedup/page_dedup.db -> emit non-duplicate canonical_pages stream & chunk manifest."""
    if not PAGE_DEDUP_DB.is_file():
        raise FileNotFoundError(f"Missing page dedup DB: {PAGE_DEDUP_DB}")

    disapproved_exact = _load_disapproved_exact_hashes()
    src = sqlite3.connect(f"file:{PAGE_DEDUP_DB}?mode=ro", uri=True)
    try:
        docs_raw = src.execute(
            "SELECT doc_id, rel_path, file_size, mtime_ns, page_count, error, scanned_at FROM documents ORDER BY rel_path"
        ).fetchall()
        pages_raw = src.execute(
            "SELECT doc_id, page_num, kind, exact_hash, body_hash FROM pages ORDER BY doc_id, page_num"
        ).fetchall()
    finally:
        src.close()

    pages_by_doc: dict[int, list[tuple[int, str, str | None, str | None]]] = {}
    for doc_id, page_num, kind, exact_hash, body_hash in pages_raw:
        pages_by_doc.setdefault(doc_id, []).append((page_num, kind, exact_hash, body_hash))

    # 1. Whole-document exact sequence dedup (identical ordered body_hash sequence across all pages)
    seq_groups: dict[str, list[tuple[int, str]]] = {}
    doc_seq_hash: dict[int, str | None] = {}
    for doc_id, rel_path, fsize, mtime_ns, page_count, err, _ in docs_raw:
        plist = pages_by_doc.get(doc_id, [])
        if page_count > 0 and not err and plist:
            tokens = [h or "blank" for _, _, _, h in plist]
            if any(t != "blank" for t in tokens):
                sig = hashlib.blake2b("|".join(tokens).encode("utf-8"), digest_size=12).hexdigest()
                doc_seq_hash[doc_id] = sig
                seq_groups.setdefault(sig, []).append((doc_id, rel_path))
            else:
                doc_seq_hash[doc_id] = None
        else:
            doc_seq_hash[doc_id] = None

    is_canon_doc: dict[int, int] = {}
    dup_cluster_of: dict[int, int | None] = {}
    cluster_idx = 0
    for sig, members in sorted(seq_groups.items(), key=lambda kv: kv[1][0][1]):
        # members already ordered by rel_path because docs_raw was ordered by rel_path
        leader_id = members[0][0]
        if len(members) > 1:
            cluster_idx += 1
            cid = cluster_idx
        else:
            cid = None
        for idx, (did, _) in enumerate(members):
            is_canon_doc[did] = 1 if idx == 0 else 0
            dup_cluster_of[did] = cid
            if did == leader_id:
                is_canon_doc[did] = 1

    doc_meta: dict[int, tuple[str, int, int]] = {}
    doc_rows = []
    for doc_id, rel_path, fsize, mtime_ns, page_count, err, scanned_at in docs_raw:
        cdoc = is_canon_doc.get(doc_id, 1)
        doc_meta[doc_id] = (rel_path, fsize, mtime_ns)
        doc_rows.append(
            (doc_id, rel_path, fsize, mtime_ns, page_count, err, doc_seq_hash.get(doc_id), dup_cluster_of.get(doc_id), cdoc, scanned_at)
        )

    # 2. Build page_occurrences & pick 1 canonical page per unique non-blank dedup_key
    # Group occurrences by dedup_key
    key_occurrences: dict[str, list[tuple[int, int, str]]] = {}
    occ_temp: list[tuple[int, int, str, str | None, str | None, str | None]] = []
    blank_pages_skipped = 0
    disapproved_override_pages = 0

    for doc_id, page_num, kind, exact_hash, body_hash in pages_raw:
        if kind in ("blank", "boilerplate_blank", "error") or not body_hash:
            blank_pages_skipped += 1
            occ_temp.append((doc_id, page_num, kind, exact_hash, body_hash, None))
            continue
        if exact_hash and exact_hash in disapproved_exact:
            dkey = f"disapproved:{doc_id}:{page_num}"
            disapproved_override_pages += 1
        else:
            dkey = body_hash
        occ_temp.append((doc_id, page_num, kind, exact_hash, body_hash, dkey))
        key_occurrences.setdefault(dkey, []).append((doc_id, page_num, kind))

    # Pick canonical representative per dedup_key: prefer is_canonical_doc=1, then smallest rel_path, then smallest page_num
    canon_for_key: dict[str, tuple[int, int, str, int, int]] = {}
    for dkey, occs in key_occurrences.items():
        best = min(
            occs,
            key=lambda item: (
                0 if is_canon_doc.get(item[0], 1) == 1 else 1,
                doc_meta[item[0]][0],
                item[1],
            ),
        )
        distinct_docs = len({o[0] for o in occs})
        canon_for_key[dkey] = (best[0], best[1], best[2], len(occs), distinct_docs)

    occ_rows = []
    duplicate_pages_skipped = 0
    for doc_id, page_num, kind, exact_hash, body_hash, dkey in occ_temp:
        if dkey is None:
            occ_rows.append((doc_id, page_num, kind, exact_hash, body_hash, None, 0, None, None))
        else:
            cdoc_id, cpage_num, _, _, _ = canon_for_key[dkey]
            is_cpage = 1 if (doc_id == cdoc_id and page_num == cpage_num) else 0
            if not is_cpage:
                duplicate_pages_skipped += 1
            occ_rows.append((doc_id, page_num, kind, exact_hash, body_hash, dkey, is_cpage, cdoc_id, cpage_num))

    conn = open_corpus_db(db_path)
    try:
        existing_scanned: dict[str, tuple[int, int, int | None]] = {
            r[0]: (r[1], r[2], r[3])
            for r in conn.execute("SELECT dedup_key, doc_id, page_num, scanned_mtime_ns FROM canonical_pages").fetchall()
        }

        canon_upserts = []
        reset_keys = []
        active_keys = set(canon_for_key.keys())

        for dkey, (cdoc_id, cpage_num, kind, occ_cnt, doc_cnt) in canon_for_key.items():
            rel_path, _, mtime_ns = doc_meta[cdoc_id]
            prev = existing_scanned.get(dkey)
            # Keep existing scanned_mtime_ns only if canonical (doc_id, page_num) didn't move
            kept_scanned = prev[2] if (prev and prev[0] == cdoc_id and prev[1] == cpage_num and not force) else None
            if prev and kept_scanned is None:
                reset_keys.append((dkey,))
            canon_upserts.append((dkey, cdoc_id, cpage_num, rel_path, kind, occ_cnt, doc_cnt, mtime_ns))

        with conn:
            conn.execute("DELETE FROM documents")
            conn.executemany(
                "INSERT INTO documents(doc_id, rel_path, file_size, mtime_ns, page_count, error, "
                "whole_doc_seq_hash, dup_cluster_id, is_canonical_doc, scanned_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                doc_rows,
            )
            conn.execute("DELETE FROM page_occurrences")
            conn.executemany(
                "INSERT INTO page_occurrences(doc_id, page_num, kind, exact_hash, body_hash, dedup_key, "
                "is_canonical_page, canonical_doc_id, canonical_page_num) VALUES (?,?,?,?,?,?,?,?,?)",
                occ_rows,
            )
            stale_keys = [(k,) for k in existing_scanned if k not in active_keys]
            if stale_keys:
                conn.executemany("DELETE FROM canonical_pages WHERE dedup_key = ?", stale_keys)

            conn.executemany(
                """
                INSERT INTO canonical_pages(dedup_key, doc_id, page_num, rel_path, kind, occurrence_count, doc_count, source_mtime_ns)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(dedup_key) DO UPDATE SET
                    doc_id = excluded.doc_id,
                    page_num = excluded.page_num,
                    rel_path = excluded.rel_path,
                    kind = excluded.kind,
                    occurrence_count = excluded.occurrence_count,
                    doc_count = excluded.doc_count,
                    source_mtime_ns = excluded.source_mtime_ns
                """,
                canon_upserts,
            )
            if force:
                conn.execute("UPDATE canonical_pages SET scanned_mtime_ns = NULL")
            elif reset_keys:
                conn.executemany("UPDATE canonical_pages SET scanned_mtime_ns = NULL WHERE dedup_key = ?", reset_keys)

        # Build pending chunks of canonical pages ONLY (is_canonical_page = 1)
        pending_rows = conn.execute(
            """
            SELECT dedup_key, doc_id, page_num, rel_path, source_mtime_ns
            FROM canonical_pages
            WHERE scanned_mtime_ns IS NULL OR scanned_mtime_ns != source_mtime_ns OR prefilter_state IS NULL
            ORDER BY doc_id, page_num
            """
        ).fetchall()
    finally:
        conn.close()

    by_pdf: dict[int, dict] = {}
    for dkey, doc_id, page_num, rel_path, mtime_ns in pending_rows:
        entry = by_pdf.get(doc_id)
        if entry is None:
            _, fsize, _ = doc_meta[doc_id]
            entry = {
                "doc_id": doc_id,
                "rel_path": rel_path,
                "file_size": fsize,
                "mtime_ns": mtime_ns,
                "pages": [],
            }
            by_pdf[doc_id] = entry
        entry["pages"].append(page_num)

    pdf_items = sorted(by_pdf.values(), key=lambda x: (-x["file_size"], x["rel_path"]))
    if limit and limit > 0:
        pdf_items = pdf_items[:limit]

    pending_canonical_pages = sum(len(item["pages"]) for item in pdf_items)
    step = max(per_chunk, 1)
    run_tag = f"{int(time.time())}-{os.getpid()}"
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)

    chunk_descriptors = []
    manifest_chunks: dict[str, list[dict]] = {}
    for idx in range(0, len(pdf_items), step):
        batch = pdf_items[idx : idx + step]
        cname = f"s{idx // step:04d}"
        manifest_chunks[cname] = [
            {
                "doc_id": it["doc_id"],
                "rel_path": it["rel_path"],
                "mtime_ns": it["mtime_ns"],
                "pages": it["pages"],
            }
            for it in batch
        ]
        chunk_descriptors.append(
            {
                "name": cname,
                "pdf_count": len(batch),
                "page_count": sum(len(it["pages"]) for it in batch),
            }
        )

    manifest_path = CHUNKS_DIR / f"manifest-{run_tag}.json"
    _atomic_write_json(manifest_path, manifest_chunks)
    rel_manifest = str(manifest_path.relative_to(ROOT))
    for cd in chunk_descriptors:
        cd["manifest"] = rel_manifest

    total_docs = len(docs_raw)
    canonical_docs = sum(1 for _, _, _, _, _, _, _, _, cdoc, _ in doc_rows if cdoc == 1)
    return {
        "total_docs": total_docs,
        "canonical_docs": canonical_docs,
        "whole_doc_duplicates_skipped": total_docs - canonical_docs,
        "total_pages": len(pages_raw),
        "canonical_unique_pages": len(canon_for_key),
        "duplicate_pages_skipped": duplicate_pages_skipped,
        "blank_pages_skipped": blank_pages_skipped,
        "disapproved_override_pages": disapproved_override_pages,
        "pending_pdfs": len(pdf_items),
        "pending_canonical_pages": pending_canonical_pages,
        "manifest": rel_manifest,
        "chunks": chunk_descriptors,
    }


def _detect_table_and_columns(words_rot: list[tuple[float, float, float, float, str]], pw: float, ph: float) -> tuple[int, int, int, str]:
    """Fast rotation-aware y-band geometry check (<1.5ms/page, zero ONNX find_tables):
    Returns (num_count_body, aligned_table_rows, col_peaks, sample_body_text).
    """
    if not words_rot:
        return 0, 0, 1, ""

    y_lo = ph * MARGIN_FRAC
    y_hi = ph * (1.0 - MARGIN_FRAC)
    body_words = []
    num_count = 0
    for x0, y0, x1, y1, txt in words_rot:
        yc = 0.5 * (y0 + y1)
        if y_lo <= yc <= y_hi:
            body_words.append((y0, x0, x1, txt))
            if DIGIT_RE.search(txt):
                num_count += 1

    if not body_words:
        return 0, 0, 1, ""

    body_words.sort(key=lambda w: (round(w[0] / 3.5), w[1]))
    lines: list[list[tuple[float, float, str]]] = []
    cur_y = -999.0
    cur_line: list[tuple[float, float, str]] = []
    for y0, x0, x1, txt in body_words:
        if abs(y0 - cur_y) > 3.5:
            if cur_line:
                lines.append(cur_line)
            cur_line = [(x0, x1, txt)]
            cur_y = y0
        else:
            cur_line.append((x0, x1, txt))
    if cur_line:
        lines.append(cur_line)

    # Detect multi-column segments per line (x-gap >= 16pt separates columns/tab stops)
    col_x_bins: dict[int, int] = {}
    multi_seg_lines: list[tuple[tuple[int, ...], bool]] = []
    gutter_mid_gaps = 0
    mid_lo, mid_hi = pw * 0.38, pw * 0.62

    for ln in lines:
        ln.sort(key=lambda t: t[0])
        seg_starts = [int(round(ln[0][0] / 12.0))]
        has_num = bool(DIGIT_RE.search(ln[0][2]))
        has_mid_gap = False
        prev_x1 = ln[0][1]
        for x0, x1, txt in ln[1:]:
            if DIGIT_RE.search(txt):
                has_num = True
            gap = x0 - prev_x1
            if gap >= 16.0:
                seg_starts.append(int(round(x0 / 12.0)))
                if mid_lo <= prev_x1 and x0 <= pw * 0.72 and mid_lo <= x0 <= mid_hi:
                    has_mid_gap = True
            prev_x1 = max(prev_x1, x1)
        if has_mid_gap:
            gutter_mid_gaps += 1
        if len(seg_starts) >= 2:
            for b in seg_starts[1:]:
                col_x_bins[b] = col_x_bins.get(b, 0) + 1
            multi_seg_lines.append((tuple(seg_starts), has_num))

    repeated_x_bins = {b for b, cnt in col_x_bins.items() if cnt >= 3}
    aligned_rows = 0
    for starts, has_num in multi_seg_lines:
        shared = sum(1 for b in starts[1:] if (b in repeated_x_bins or (b - 1) in repeated_x_bins or (b + 1) in repeated_x_bins))
        if shared >= 1 and (len(starts) >= 3 or has_num):
            aligned_rows += 1

    col_peaks = 2 if (len(lines) >= 10 and gutter_mid_gaps >= max(5, int(0.35 * len(lines)))) else 1
    sample_txt = " ".join(w[3] for w in body_words[:180])
    return num_count, aligned_rows, col_peaks, sample_txt


def _classify_page(
    kind: str,
    word_count: int,
    num_count: int,
    has_text: int,
    widget_count: int,
    img_count: int,
    img_ratio: float,
    geha_img_count: int,
    cdrawings: int,
    is_vector_bomb: int,
    n_rect: int,
    n_hlines: int,
    n_curve: int,
    n_fills: int,
    draw_frac: float,
    aligned_table_rows: int,
    col_peaks: int,
    form_cue: int,
    caption_cue: int,
) -> tuple[str, str, str]:
    """Return (prefilter_state, prefilter_reason, structural_stratum)."""
    # 1. Scanned / image-only pages
    if kind == "image_only" or (word_count < 15 and (img_ratio >= 0.45 or (img_count >= 1 and cdrawings <= VECTOR_BOMB_LIMIT))):
        return "clear_scan", "word_count<15_with_raster_image", "image_scan"

    # 2. Vector bombs (>1,500 drawings)
    if is_vector_bomb:
        if word_count < 15 and num_count < 3:
            return "clear_decor", f"cdrawings={cdrawings}_decor_vector_bomb", "decorative_or_vector_bomb"
        return "indecisive", f"cdrawings={cdrawings}_text_vector_quarantine", "decorative_or_vector_bomb"

    # 3. Interactive / visual fillable forms
    if widget_count >= 2 or (widget_count == 1 and form_cue == 1) or (form_cue == 1 and n_rect >= 8 and aligned_table_rows < 3):
        return "clear_forward", f"widgets={widget_count}_form_cue={form_cue}", "fillable_form"

    # 4. Ruled or borderless/multi-column tables
    if (n_hlines >= 3 or n_rect >= 6) and (aligned_table_rows >= 2 or num_count >= 4):
        return "clear_forward", f"ruled_table_hlines={n_hlines}_rects={n_rect}_aligned={aligned_table_rows}", "ruled_table"
    if aligned_table_rows >= 4 or (aligned_table_rows >= 3 and num_count >= 5):
        if n_hlines >= 2 or n_rect >= 3:
            return "clear_forward", f"ruled_aligned_rows={aligned_table_rows}", "ruled_table"
        return "clear_forward", f"borderless_aligned_rows={aligned_table_rows}_nums={num_count}", "borderless_or_multicol_table"

    # 5. Quantitative chart / embedded figure candidates
    if (n_curve >= 20 and n_fills >= 3 and draw_frac >= 0.06 and num_count >= 3) or (
        caption_cue == 1 and (geha_img_count >= 1 or n_curve >= 12 or n_fills >= 3)
    ):
        return "clear_forward", f"chart_cue_curves={n_curve}_fills={n_fills}_imgs={geha_img_count}", "quant_chart_or_figure"

    if geha_img_count >= 1 and has_text == 1 and (num_count >= 4 or caption_cue == 1):
        return "clear_forward", f"embedded_figure_imgs={geha_img_count}_nums={num_count}", "quant_chart_or_figure"

    # 6. Strict clear_prose fast-exit (never needs Docling)
    if (
        has_text == 1
        and aligned_table_rows == 0
        and n_hlines < 2
        and n_rect < 3
        and n_curve < 10
        and n_fills <= 1
        and geha_img_count == 0
        and widget_count == 0
        and caption_cue == 0
    ):
        stratum = "pure_prose_2col" if col_peaks >= 2 else "pure_prose_1col"
        return "clear_prose", f"clean_prose_{stratum}", stratum

    # 7. Low-text decorative / cover pages
    if word_count < 25 and num_count < 3 and aligned_table_rows == 0 and widget_count == 0:
        return "clear_decor", "low_text_cover_or_decor", "decorative_or_vector_bomb"

    # 8. Clear forward secondary signals vs indecisive gray-zone
    if n_hlines >= 3 or n_rect >= 5 or (num_count >= 8 and col_peaks >= 2) or aligned_table_rows >= 2:
        stratum = "ruled_table" if (n_hlines >= 3 or n_rect >= 5) else "borderless_or_multicol_table"
        return "clear_forward", f"secondary_table_signal_h={n_hlines}_r={n_rect}_rows={aligned_table_rows}", stratum

    return "indecisive", "gray_zone_forwarded_to_docling", "indecisive_gray_zone"


def _measure_single_pdf(item: dict) -> list[tuple]:
    """Measure Stage 1 PyMuPDF metrics ONLY on item['pages'] (is_canonical_page = 1)."""
    doc_id = int(item["doc_id"])
    rel_path = str(item["rel_path"])
    mtime_ns = int(item["mtime_ns"])
    page_nums: list[int] = item["pages"]
    full_path = ROOT / rel_path
    now = _now_iso()
    out: list[tuple] = []

    try:
        doc = pymupdf.open(str(full_path))
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:140]}"
        for pno in page_nums:
            out.append(
                (
                    mtime_ns, 0.0, 0.0, 0, 0, 0, 0, 0, 0, 0.0, 0, 0, 0,
                    0, 0, 0, 0, 0, 0.0, 0, 1, 0, 0,
                    "indecisive", "pdf_open_error", "indecisive_gray_zone", err, now,
                    doc_id, pno,
                )
            )
        return out

    try:
        n_pages = len(doc)
        for pno in page_nums:
            if pno < 1 or pno > n_pages:
                continue
            try:
                page = doc[pno - 1]
                rect = page.rect
                pw = round(float(rect.width), 2)
                ph = round(float(rect.height), 2)
                page_area = max(pw * ph, 1.0)
                rot = int(page.rotation) % 360

                raw_words = page.get_text("words")
                if rot != 0:
                    mat = page.rotation_matrix
                    words_rot = []
                    for w in raw_words:
                        r = pymupdf.Rect(w[0], w[1], w[2], w[3]) * mat
                        words_rot.append((r.x0, r.y0, r.x1, r.y1, w[4]))
                else:
                    words_rot = [(w[0], w[1], w[2], w[3], w[4]) for w in raw_words]

                word_count = len(words_rot)
                has_text = 1 if word_count >= 15 else 0
                num_count, aligned_rows, col_peaks, sample_txt = _detect_table_and_columns(words_rot, pw, ph)
                caption_cue = 1 if CAPTION_RE.search(sample_txt) else 0
                form_cue = 1 if FORM_CUE_RE.search(sample_txt) else 0

                try:
                    widget_count = sum(1 for _ in (page.widgets() or ()))
                except Exception:
                    widget_count = 0

                # Images & GEHA significant-image filter
                imgs = page.get_images(full=False)
                img_count = len(imgs)
                img_area_sum = 0.0
                geha_img_count = 0
                seen_xrefs: set[int] = set()
                for im in imgs[:40]:
                    xref = im[0]
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)
                    try:
                        for ir in page.get_image_rects(xref):
                            clipped = ir & rect
                            if clipped.is_empty:
                                continue
                            iw, ih = clipped.width, clipped.height
                            ia = iw * ih
                            img_area_sum += ia
                            if (ia / page_area >= 0.04) or (iw / max(pw, 1.0) >= 0.30 and ih / max(ph, 1.0) >= 0.08) or (iw >= 100 and ih >= 70):
                                geha_img_count += 1
                    except Exception:
                        pass
                img_ratio = round(min(img_area_sum / page_area, 1.0), 4)

                # Fast C-level vector guard BEFORE iterating drawings
                cdraws = page.get_cdrawings()
                cdrawings = len(cdraws)
                is_vector_bomb = 1 if cdrawings > VECTOR_BOMB_LIMIT else 0
                n_rect = n_line = n_hlines = n_curve = n_fills = 0
                draw_frac = 1.0 if is_vector_bomb else 0.0

                if not is_vector_bomb and cdrawings > 0:
                    ux0, uy0, ux1, uy1 = pw, ph, 0.0, 0.0
                    has_draw_box = False
                    for d in cdraws:
                        fill = d.get("fill")
                        if fill is not None:
                            n_fills += 1
                        dr = d.get("rect")
                        if dr is not None:
                            dx0, dy0, dx1, dy1 = float(dr[0]), float(dr[1]), float(dr[2]), float(dr[3])
                            dw, dh = abs(dx1 - dx0), abs(dy1 - dy0)
                            # Ignore full-page background rectangle
                            if dw < pw * 0.94 or dh < ph * 0.94:
                                ux0 = min(ux0, dx0)
                                uy0 = min(uy0, dy0)
                                ux1 = max(ux1, dx1)
                                uy1 = max(uy1, dy1)
                                has_draw_box = True
                        for it in d.get("items", ()):
                            op = it[0]
                            if op == "re":
                                n_rect += 1
                                rr = it[1]
                                if abs(float(rr[2]) - float(rr[0])) >= pw * 0.20 and abs(float(rr[3]) - float(rr[1])) <= 3.0:
                                    n_hlines += 1
                            elif op == "l":
                                n_line += 1
                                p1, p2 = it[1], it[2]
                                if abs(float(p1[1]) - float(p2[1])) <= 2.0 and abs(float(p2[0]) - float(p1[0])) >= pw * 0.18:
                                    n_hlines += 1
                            elif op in ("c", "qu"):
                                n_curve += 1
                    if has_draw_box and ux1 > ux0 and uy1 > uy0:
                        draw_frac = round(min(((ux1 - ux0) * (uy1 - uy0)) / page_area, 1.0), 4)

                kind_guess = "image_only" if (word_count < 15 and img_count > 0) else "text"
                pstate, preason, stratum = _classify_page(
                    kind=kind_guess,
                    word_count=word_count,
                    num_count=num_count,
                    has_text=has_text,
                    widget_count=widget_count,
                    img_count=img_count,
                    img_ratio=img_ratio,
                    geha_img_count=geha_img_count,
                    cdrawings=cdrawings,
                    is_vector_bomb=is_vector_bomb,
                    n_rect=n_rect,
                    n_hlines=n_hlines,
                    n_curve=n_curve,
                    n_fills=n_fills,
                    draw_frac=draw_frac,
                    aligned_table_rows=aligned_rows,
                    col_peaks=col_peaks,
                    form_cue=form_cue,
                    caption_cue=caption_cue,
                )

                out.append(
                    (
                        mtime_ns, pw, ph, rot, word_count, num_count, has_text,
                        widget_count, img_count, img_ratio, geha_img_count,
                        cdrawings, is_vector_bomb, n_rect, n_line, n_hlines, n_curve, n_fills, draw_frac,
                        aligned_rows, col_peaks, form_cue, caption_cue,
                        pstate, preason, stratum, None, now,
                        doc_id, pno,
                    )
                )
            except Exception as pe:
                out.append(
                    (
                        mtime_ns, 0.0, 0.0, 0, 0, 0, 0, 0, 0, 0.0, 0, 0, 0,
                        0, 0, 0, 0, 0, 0.0, 0, 1, 0, 0,
                        "indecisive", "page_measure_error", "indecisive_gray_zone",
                        f"{type(pe).__name__}: {str(pe)[:140]}", now,
                        doc_id, pno,
                    )
                )
    finally:
        doc.close()

    return out


def upsert_canonical_metrics(rows: list[tuple], db_path: Path = CORPUS_DB) -> int:
    if not rows:
        return 0
    conn = open_corpus_db(db_path)
    try:
        with conn:
            conn.executemany(
                """
                UPDATE canonical_pages SET
                    scanned_mtime_ns = ?,
                    width = ?, height = ?, rotation = ?,
                    word_count = ?, num_count = ?, has_text = ?,
                    widget_count = ?, img_count = ?, img_ratio = ?, geha_img_count = ?,
                    cdrawings = ?, is_vector_bomb = ?, n_rect = ?, n_line = ?, n_hlines = ?,
                    n_curve = ?, n_fills = ?, draw_frac = ?,
                    aligned_table_rows = ?, col_peaks = ?, form_cue = ?, caption_cue = ?,
                    prefilter_state = ?, prefilter_reason = ?, structural_stratum = ?,
                    scan_error = ?, scanned_at = ?
                WHERE doc_id = ? AND page_num = ?
                """,
                rows,
            )
        return len(rows)
    finally:
        conn.close()


def load_chunk_items(manifest_rel: str, chunk_name: str) -> list[dict]:
    mpath = ROOT / manifest_rel
    data = json.loads(mpath.read_text(encoding="utf-8"))
    return data[chunk_name]


def scan_chunk_items(
    items: list[dict],
    heartbeat_cb: Callable[[int, int], None] | None = None,
    db_path: Path = CORPUS_DB,
) -> dict:
    """Scan a chunk of PDFs (only their canonical non-duplicate pages) and commit to corpus.db."""
    all_rows: list[tuple] = []
    errors = 0
    total = len(items)
    for idx, item in enumerate(items, 1):
        rows = _measure_single_pdf(item)
        for r in rows:
            if r[26] is not None:
                errors += 1
        all_rows.extend(rows)
        if len(all_rows) >= 400:
            upsert_canonical_metrics(all_rows, db_path=db_path)
            all_rows.clear()
        if heartbeat_cb is not None:
            heartbeat_cb(idx, total)

    if all_rows:
        upsert_canonical_metrics(all_rows, db_path=db_path)

    total_pages = sum(len(it["pages"]) for it in items)
    return {
        "pdfs": total,
        "canonical_pages_scanned": total_pages,
        "errors": errors,
    }


def finalize_step1(db_path: Path = CORPUS_DB, summary_path: Path = SUMMARY_JSON) -> dict:
    """Ingest existing Docling metadata, materialize document_routes rollups, and write summary JSON."""
    conn = open_corpus_db(db_path)
    try:
        doc_pages_map: dict[str, tuple[int, int]] = {
            r[0]: (r[1], r[2]) for r in conn.execute("SELECT rel_path, doc_id, page_count FROM documents").fetchall()
        }

        # 1. Ingest precomputed table-extraction/docling/*/*/tables.json
        docling_rows = []
        # Map (doc_id, page_num) -> table_count AND dedup_key -> max table_count across any occurrence!
        occ_to_dkey: dict[tuple[int, int], str] = {
            (r[0], r[1]): r[2]
            for r in conn.execute("SELECT doc_id, page_num, dedup_key FROM page_occurrences WHERE dedup_key IS NOT NULL").fetchall()
        }
        dkey_in_range: set[str] = set()
        dkey_tables: dict[str, int] = {}

        if DOCLING_DIR.is_dir():
            seen_sources: dict[str, tuple[str, int, int, int, int, int]] = {}
            for tj in sorted(DOCLING_DIR.glob("*/*/tables.json")):
                try:
                    meta = json.loads(tj.read_text(encoding="utf-8"))
                except Exception:
                    continue
                src = str(meta.get("source") or "").strip()
                if not src:
                    continue
                pr = meta.get("page_range") or [1, 0]
                p_start = int(pr[0]) if len(pr) >= 1 else 1
                p_end = int(pr[1]) if len(pr) >= 2 else p_start
                tables = meta.get("tables") or []
                errs = meta.get("errors") or []
                info = doc_pages_map.get(src)
                pcount = info[1] if info else 0
                is_full = 1 if (pcount > 0 and p_start <= 1 and p_end >= pcount) else 0
                run_rel = str(tj.parent.relative_to(ROOT))
                prev = seen_sources.get(src)
                if prev is None or len(tables) > prev[4]:
                    seen_sources[src] = (run_rel, p_start, p_end, is_full, len(tables), len(errs))
                if info:
                    did = info[0]
                    for pno in range(max(p_start, 1), p_end + 1):
                        dk = occ_to_dkey.get((did, pno))
                        if dk:
                            dkey_in_range.add(dk)
                    per_page_cnt: dict[int, int] = {}
                    for tb in tables:
                        pno = int(tb.get("page") or 0)
                        if pno > 0:
                            per_page_cnt[pno] = per_page_cnt.get(pno, 0) + 1
                    for pno, tcnt in per_page_cnt.items():
                        dk = occ_to_dkey.get((did, pno))
                        if dk:
                            dkey_tables[dk] = max(dkey_tables.get(dk, 0), tcnt)

            docling_rows = [
                (src, vals[0], vals[1], vals[2], vals[3], vals[4], vals[5])
                for src, vals in sorted(seen_sources.items())
            ]

        with conn:
            conn.execute("DELETE FROM docling_runs")
            if docling_rows:
                conn.executemany(
                    "INSERT INTO docling_runs(rel_path, run_dir, page_start, page_end, is_full_range, table_count, error_count) "
                    "VALUES (?,?,?,?,?,?,?)",
                    docling_rows,
                )
            conn.execute("UPDATE canonical_pages SET has_precomputed_docling = 0, docling_table_count = 0")
            if dkey_in_range:
                conn.executemany(
                    "UPDATE canonical_pages SET has_precomputed_docling = 1, docling_table_count = ? WHERE dedup_key = ?",
                    [(dkey_tables.get(dk, 0), dk) for dk in dkey_in_range],
                )

        # 1b. Apply the 5-category routing + independent multi-label flags
        apply_5_category_routing(conn)

        with conn:
            # 2. Materialize document_routes via pointer join (page_occurrences -> canonical_pages)
            now = _now_iso()
            conn.execute("DELETE FROM document_routes")
            conn.execute(
                """
                INSERT INTO document_routes(
                    doc_id, router_version, is_canonical_doc, page_count,
                    unique_canon_pages, shared_dup_pages, blank_pages,
                    clear_prose_pages, clear_scan_pages, clear_decor_pages,
                    clear_forward_pages, indecisive_pages,
                    table_candidate_pages, form_pages, chart_candidate_pages, vector_bomb_pages,
                    doc_profile, routed_at
                )
                SELECT
                    d.doc_id,
                    ?,
                    d.is_canonical_doc,
                    d.page_count,
                    COALESCE(SUM(CASE WHEN o.is_canonical_page = 1 THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN o.dedup_key IS NOT NULL AND o.is_canonical_page = 0 THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN o.dedup_key IS NULL THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN c.prefilter_state = 'clear_prose' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN c.prefilter_state = 'clear_scan' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN c.prefilter_state = 'clear_decor' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN c.prefilter_state = 'clear_forward' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN c.prefilter_state = 'indecisive' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN c.structural_stratum IN ('ruled_table', 'borderless_or_multicol_table') THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN c.structural_stratum = 'fillable_form' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN c.structural_stratum = 'quant_chart_or_figure' THEN 1 ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN COALESCE(c.is_vector_bomb, 0) = 1 THEN 1 ELSE 0 END), 0),
                    CASE
                        WHEN d.page_count = 0 OR d.error IS NOT NULL THEN 'quarantined'
                        WHEN COALESCE(SUM(CASE WHEN c.prefilter_state = 'clear_scan' THEN 1 ELSE 0 END), 0) >= d.page_count * 0.8 THEN 'full_scan'
                        WHEN COALESCE(SUM(CASE WHEN c.prefilter_state = 'clear_scan' THEN 1 ELSE 0 END), 0) > 0 THEN 'mixed_scan'
                        WHEN COALESCE(SUM(CASE WHEN c.structural_stratum = 'fillable_form' THEN 1 ELSE 0 END), 0) > 0 THEN 'fillable_form'
                        WHEN COALESCE(SUM(CASE WHEN c.structural_stratum = 'quant_chart_or_figure' THEN 1 ELSE 0 END), 0) > 0
                             AND COALESCE(SUM(CASE WHEN c.structural_stratum IN ('ruled_table', 'borderless_or_multicol_table') THEN 1 ELSE 0 END), 0) > 0
                             THEN 'mixed_tables_figures'
                        WHEN COALESCE(SUM(CASE WHEN c.structural_stratum IN ('ruled_table', 'borderless_or_multicol_table') THEN 1 ELSE 0 END), 0) > 0
                             THEN 'native_tables'
                        ELSE 'pure_prose'
                    END,
                    ?
                FROM documents d
                LEFT JOIN page_occurrences o ON o.doc_id = d.doc_id
                LEFT JOIN canonical_pages c  ON c.dedup_key = o.dedup_key
                GROUP BY d.doc_id
                """,
                (ROUTER_VERSION, now),
            )

        # 3. Compute verified summary metrics across the deduplicated canonical_pages stream
        total_docs, canon_docs = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(is_canonical_doc), 0) FROM documents"
        ).fetchone()
        total_occ, canon_occ, dup_occ, blank_occ = conn.execute(
            """
            SELECT
                COUNT(*),
                COALESCE(SUM(CASE WHEN is_canonical_page = 1 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN dedup_key IS NOT NULL AND is_canonical_page = 0 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN dedup_key IS NULL THEN 1 ELSE 0 END), 0)
            FROM page_occurrences
            """
        ).fetchone()

        scanned_canon = conn.execute(
            "SELECT COUNT(*) FROM canonical_pages WHERE prefilter_state IS NOT NULL"
        ).fetchone()[0]
        unscanned_canon = conn.execute(
            "SELECT COUNT(*) FROM canonical_pages WHERE prefilter_state IS NULL"
        ).fetchone()[0]
        vector_bombs = conn.execute(
            "SELECT COUNT(*) FROM canonical_pages WHERE is_vector_bomb = 1"
        ).fetchone()[0]
        rotated_pages = conn.execute(
            "SELECT COUNT(*) FROM canonical_pages WHERE COALESCE(rotation, 0) != 0"
        ).fetchone()[0]
        docling_covered_pages, docling_table_pages = conn.execute(
            """
            SELECT
                COALESCE(SUM(has_precomputed_docling), 0),
                COALESCE(SUM(CASE WHEN docling_table_count > 0 THEN 1 ELSE 0 END), 0)
            FROM canonical_pages
            """
        ).fetchone()

        denom = max(scanned_canon, 1)
        by_prefilter = [
            {
                "state": st or "unscanned",
                "pages": cnt,
                "pct": round(100.0 * cnt / denom, 2),
                "pdfs": dcnt,
            }
            for st, cnt, dcnt in conn.execute(
                """
                SELECT prefilter_state, COUNT(*), COUNT(DISTINCT doc_id)
                FROM canonical_pages
                WHERE prefilter_state IS NOT NULL
                GROUP BY prefilter_state
                ORDER BY COUNT(*) DESC
                """
            ).fetchall()
        ]

        by_stratum = [
            {
                "stratum": st or "unscanned",
                "pages": cnt,
                "pct": round(100.0 * cnt / denom, 2),
                "pdfs": dcnt,
                "docling_already_covered": dcov,
            }
            for st, cnt, dcnt, dcov in conn.execute(
                """
                SELECT structural_stratum, COUNT(*), COUNT(DISTINCT doc_id), COALESCE(SUM(has_precomputed_docling), 0)
                FROM canonical_pages
                WHERE prefilter_state IS NOT NULL
                GROUP BY structural_stratum
                ORDER BY COUNT(*) DESC
                """
            ).fetchall()
        ]

        by_route_category = [
            {
                "category": cat or "unscanned",
                "pages": cnt,
                "pct": round(100.0 * cnt / denom, 2),
                "pdfs": dcnt,
                "docling_already_covered": dcov,
            }
            for cat, cnt, dcnt, dcov in conn.execute(
                """
                SELECT route_category, COUNT(*), COUNT(DISTINCT doc_id), COALESCE(SUM(has_precomputed_docling), 0)
                FROM canonical_pages
                WHERE route_category IS NOT NULL
                GROUP BY route_category
                ORDER BY COUNT(*) DESC
                """
            ).fetchall()
        ]
        blank_form_pages, blank_form_pdfs = conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT doc_id) FROM canonical_pages WHERE is_blank_form = 1"
        ).fetchone()
        kff_ey_pages, kff_ey_pdfs = conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT doc_id) FROM canonical_pages WHERE has_kff_ey_figure = 1"
        ).fetchone()

        by_doc_profile = [
            {"profile": prof, "canonical_docs": cnt}
            for prof, cnt in conn.execute(
                """
                SELECT doc_profile, COUNT(*)
                FROM document_routes
                WHERE is_canonical_doc = 1
                GROUP BY doc_profile
                ORDER BY COUNT(*) DESC
                """
            ).fetchall()
        ]

        summary = {
            "workflow": "step1_united",
            "router_version": ROUTER_VERSION,
            "generated_at": _now_iso(),
            "corpus_db": str(db_path.relative_to(ROOT)),
            "dedup_stream": {
                "total_docs": total_docs,
                "canonical_docs": canon_docs,
                "whole_doc_duplicates_skipped": total_docs - canon_docs,
                "total_raw_pages": total_occ,
                "canonical_unique_pages": canon_occ,
                "duplicate_pages_skipped": dup_occ,
                "blank_pages_skipped": blank_occ,
                "dedup_reduction_pct": round(100.0 * (total_occ - canon_occ) / max(total_occ, 1), 2),
            },
            "scan_coverage": {
                "canonical_pages_scanned": scanned_canon,
                "canonical_pages_unscanned": unscanned_canon,
                "vector_bomb_pages_guarded": vector_bombs,
                "rotated_pages_transformed": rotated_pages,
                "precomputed_docling_unique_pages": docling_covered_pages,
                "precomputed_docling_table_pages": docling_table_pages,
            },
            "by_route_category": by_route_category,
            "multi_label_flags": {
                "blank_form_pages": blank_form_pages,
                "blank_form_pdfs": blank_form_pdfs,
                "kff_ey_figure_pages": kff_ey_pages,
                "kff_ey_figure_pdfs": kff_ey_pdfs,
            },
            "by_prefilter_state": by_prefilter,
            "by_structural_stratum": by_stratum,
            "by_canonical_doc_profile": by_doc_profile,
        }
        _atomic_write_json(summary_path, summary)
        return summary
    finally:
        conn.close()


def cmd_run(args: argparse.Namespace) -> None:
    t0 = time.time()
    plan = sync_dedup_stream(force=args.force, limit=args.limit, per_chunk=args.per_chunk)
    print(
        f"[step1_united] Dedup stream: {plan['total_docs']} docs -> {plan['canonical_docs']} canonical docs | "
        f"{plan['total_pages']} raw pages -> {plan['canonical_unique_pages']} unique non-dup pages "
        f"(skipped {plan['duplicate_pages_skipped']} dup + {plan['blank_pages_skipped']} blank). "
        f"Pending scan: {plan['pending_canonical_pages']} pages across {plan['pending_pdfs']} PDFs ({len(plan['chunks'])} chunks).",
        flush=True,
    )
    if plan["chunks"]:
        manifest_rel = plan["manifest"]
        chunk_items_list = [load_chunk_items(manifest_rel, c["name"]) for c in plan["chunks"]]
        done_pages = 0
        with Pool(processes=args.workers) as pool:
            for idx, res in enumerate(pool.imap_unordered(scan_chunk_items, chunk_items_list, chunksize=1), 1):
                done_pages += res["canonical_pages_scanned"]
                if idx % 10 == 0 or idx == len(chunk_items_list):
                    el = max(time.time() - t0, 0.001)
                    print(
                        f"  chunk {idx}/{len(chunk_items_list)} | {done_pages}/{plan['pending_canonical_pages']} unique pages "
                        f"({done_pages / el:.0f} pages/s)",
                        flush=True,
                    )
    summary = finalize_step1()
    print(f"[step1_united] Done in {time.time() - t0:.1f}s -> {SUMMARY_JSON}", flush=True)
    print(json.dumps(summary["by_prefilter_state"], indent=2))
    print(json.dumps(summary["by_structural_stratum"], indent=2))


def cmd_selftest() -> None:
    tmp_db = DATA_DIR / "selftest_corpus.db"
    tmp_sum = DATA_DIR / "selftest_summary.json"
    if tmp_db.exists():
        tmp_db.unlink()
    plan = sync_dedup_stream(force=True, limit=5, per_chunk=3, db_path=tmp_db)
    assert plan["total_docs"] >= 4423, f"expected >=4423 docs, got {plan['total_docs']}"
    assert plan["canonical_unique_pages"] > 400000, "expected >400k canonical unique pages"
    for c in plan["chunks"]:
        items = load_chunk_items(plan["manifest"], c["name"])
        scan_chunk_items(items, db_path=tmp_db)
    summary = finalize_step1(db_path=tmp_db, summary_path=tmp_sum)
    assert summary["scan_coverage"]["canonical_pages_scanned"] == plan["pending_canonical_pages"]
    tmp_db.unlink(missing_ok=True)
    tmp_sum.unlink(missing_ok=True)
    print("selftest OK:", plan["canonical_unique_pages"], "unique non-duplicate pages verified.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Step 1 (R0) deduplicated page stream & PyMuPDF prefilter router")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run")
    p_run.add_argument("--workers", type=int, default=8)
    p_run.add_argument("--limit", type=int, default=0)
    p_run.add_argument("--per-chunk", type=int, default=30)
    p_run.add_argument("--force", action="store_true")

    sub.add_parser("reroute")
    sub.add_parser("report")
    sub.add_parser("selftest")

    args = ap.parse_args()
    if args.cmd == "run":
        cmd_run(args)
    elif args.cmd == "reroute":
        t0 = time.time()
        summary = finalize_step1()
        print(f"[router] 5-category reroute done in {time.time() - t0:.1f}s -> {SUMMARY_JSON}")
        print(json.dumps(summary["by_route_category"], indent=2))
        print(json.dumps(summary["multi_label_flags"], indent=2))
    elif args.cmd == "report":
        if SUMMARY_JSON.is_file():
            print(SUMMARY_JSON.read_text(encoding="utf-8"))
        else:
            print(json.dumps(finalize_step1(), indent=2))
    elif args.cmd == "selftest":
        cmd_selftest()


if __name__ == "__main__":
    main()
