#!/usr/bin/env python3
"""Page-level duplicate detection across all PDFs under pdfs/, stored in SQLite (dedup/page_dedup.db).

Classifies every page and computes two hashes for text pages:
  - exact_hash: blake2b of normalized full-page text
  - body_hash:  blake2b of normalized body text excluding top/bottom 8% margin bands
                (so identical boilerplate pages match even when page numbers or footers differ)

Image-only / scanned pages (<15 words with embedded images) are hashed from a fast 36-DPI
grayscale raster so distinct scans never collide on empty text.

Usage:
    bin/py src/dedup/page_dedup.py run [--workers 8] [--limit 0] [--force]
    bin/py src/dedup/page_dedup.py report [--top 20]
    bin/py src/dedup/page_dedup.py compare <rel_pdf_a> <rel_pdf_b>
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

ROOT = Path(__file__).resolve().parents[2]
PDFS_DIR = ROOT / "pdfs"
DB_PATH = ROOT / "dedup" / "page_dedup.db"
SUMMARY_PATH = ROOT / "dedup" / "page_dedup_summary.json"

MARGIN_FRAC = 0.08  # strip top 8% / bottom 8% for body_hash (running headers & page numbers)
MIN_TEXT_WORDS = 15
INTENTIONALLY_BLANK_RE = re.compile(r"intentionally\s+left\s+blank", re.I)

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS documents (
    doc_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    rel_path    TEXT NOT NULL UNIQUE,
    file_size   INTEGER NOT NULL,
    mtime_ns    INTEGER NOT NULL,
    page_count  INTEGER NOT NULL,
    error       TEXT,
    scanned_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pages (
    doc_id      INTEGER NOT NULL,
    page_num    INTEGER NOT NULL,
    kind        TEXT NOT NULL,     -- text | image_only | blank | boilerplate_blank | error
    word_count  INTEGER NOT NULL,
    img_count   INTEGER NOT NULL,
    cdrawings   INTEGER NOT NULL,
    exact_hash  TEXT,
    body_hash   TEXT,
    sample_text TEXT,
    PRIMARY KEY (doc_id, page_num),
    FOREIGN KEY (doc_id) REFERENCES documents(doc_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_pages_body_hash  ON pages(body_hash)  WHERE body_hash IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_pages_exact_hash ON pages(exact_hash) WHERE exact_hash IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_pages_kind       ON pages(kind);

CREATE TABLE IF NOT EXISTS page_clusters (
    body_hash          TEXT PRIMARY KEY,
    kind               TEXT NOT NULL,
    doc_count          INTEGER NOT NULL,
    page_count         INTEGER NOT NULL,
    canonical_doc_id   INTEGER NOT NULL,
    canonical_page_num INTEGER NOT NULL,
    sample_text        TEXT
);

CREATE INDEX IF NOT EXISTS idx_clusters_counts ON page_clusters(doc_count DESC, page_count DESC);

CREATE TABLE IF NOT EXISTS exact_page_clusters (
    exact_hash         TEXT PRIMARY KEY,
    kind               TEXT NOT NULL,
    doc_count          INTEGER NOT NULL,
    page_count         INTEGER NOT NULL,
    canonical_doc_id   INTEGER NOT NULL,
    canonical_page_num INTEGER NOT NULL,
    sample_text        TEXT
);

CREATE INDEX IF NOT EXISTS idx_exact_clusters_counts ON exact_page_clusters(doc_count DESC, page_count DESC);
"""


def _hash_bytes(b: bytes) -> str:
    return hashlib.blake2b(b, digest_size=12).hexdigest()


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def open_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=60)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_SQL)
    return conn


def scan_pdf(rel_path: str) -> dict:
    """Scan one PDF and return per-page hashes & metadata (runs inside worker process)."""
    import pymupdf

    full = ROOT / rel_path
    st = full.stat()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    pages: list[tuple] = []
    try:
        with pymupdf.open(full) as doc:
            page_count = len(doc)
            for idx, page in enumerate(doc, 1):
                try:
                    rect = page.rect
                    h = max(rect.height, 1.0)
                    y_lo, y_hi = h * MARGIN_FRAC, h * (1.0 - MARGIN_FRAC)

                    words = page.get_text("words")  # (x0, y0, x1, y1, word, block, line, word_no)
                    full_text = " ".join(w[4] for w in words)
                    body_text = " ".join(w[4] for w in words if w[1] >= y_lo and w[3] <= y_hi)

                    full_norm = _norm(full_text)
                    body_norm = _norm(body_text) or full_norm
                    word_count = len(full_norm.split()) if full_norm else 0
                    img_count = 0
                    cdrawings = 0

                    if word_count <= 12 and INTENTIONALLY_BLANK_RE.search(full_text):
                        kind = "boilerplate_blank"
                        exact_h = _hash_bytes(b"boilerplate_blank")
                        body_h = exact_h
                        sample = full_text[:120]
                    elif word_count < MIN_TEXT_WORDS:
                        img_count = len(page.get_images(full=False))
                        cdrawings = len(page.get_cdrawings())
                        if word_count == 0 and img_count == 0 and cdrawings < 5:
                            kind = "blank"
                            exact_h = None
                            body_h = None
                            sample = ""
                        else:
                            kind = "image_only"
                            # Low-res 36-DPI grayscale pixmap hash distinguishes scanned pages fast
                            pix = page.get_pixmap(dpi=36, colorspace=pymupdf.csGRAY, alpha=False)
                            img_h = "img:" + _hash_bytes(f"{pix.width}x{pix.height}:".encode() + pix.samples)
                            exact_h = img_h
                            body_h = img_h
                            sample = full_text[:120]
                    else:
                        kind = "text"
                        exact_h = _hash_bytes(full_norm.encode("utf-8"))
                        body_h = _hash_bytes(body_norm.encode("utf-8"))
                        sample = " ".join(full_text.split())[:140]

                    pages.append((idx, kind, word_count, img_count, cdrawings, exact_h, body_h, sample))
                except Exception as e:  # noqa: BLE001
                    pages.append((idx, "error", 0, 0, 0, None, None, f"{type(e).__name__}: {str(e)[:100]}"))
        return {
            "rel_path": rel_path,
            "file_size": st.st_size,
            "mtime_ns": st.st_mtime_ns,
            "page_count": page_count,
            "error": None,
            "scanned_at": now,
            "pages": pages,
        }
    except Exception as e:  # noqa: BLE001
        return {
            "rel_path": rel_path,
            "file_size": st.st_size,
            "mtime_ns": st.st_mtime_ns,
            "page_count": 0,
            "error": f"{type(e).__name__}: {str(e)[:150]}",
            "scanned_at": now,
            "pages": [],
        }


def upsert_pdf_records(conn: sqlite3.Connection, records: list[dict]) -> None:
    """Atomically upsert scanned PDF + page rows into SQLite."""
    with conn:
        for rec in records:
            row = conn.execute("SELECT doc_id FROM documents WHERE rel_path = ?", (rec["rel_path"],)).fetchone()
            if row:
                doc_id = row[0]
                conn.execute(
                    "UPDATE documents SET file_size=?, mtime_ns=?, page_count=?, error=?, scanned_at=? WHERE doc_id=?",
                    (rec["file_size"], rec["mtime_ns"], rec["page_count"], rec["error"], rec["scanned_at"], doc_id),
                )
                conn.execute("DELETE FROM pages WHERE doc_id = ?", (doc_id,))
            else:
                cur = conn.execute(
                    "INSERT INTO documents(rel_path, file_size, mtime_ns, page_count, error, scanned_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (rec["rel_path"], rec["file_size"], rec["mtime_ns"], rec["page_count"], rec["error"], rec["scanned_at"]),
                )
                doc_id = cur.lastrowid
            if rec["pages"]:
                conn.executemany(
                    "INSERT INTO pages(doc_id, page_num, kind, word_count, img_count, cdrawings, exact_hash, body_hash, sample_text) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [(doc_id, *p) for p in rec["pages"]],
                )


def rebuild_clusters(conn: sqlite3.Connection, summary_path: Path = SUMMARY_PATH) -> dict:
    """Materialize page_clusters and exact_page_clusters tables and write summary JSON."""
    with conn:
        conn.execute("DELETE FROM page_clusters")
        conn.execute(
            """
            INSERT INTO page_clusters(body_hash, kind, doc_count, page_count, canonical_doc_id, canonical_page_num, sample_text)
            SELECT
                p.body_hash,
                MIN(p.kind),
                COUNT(DISTINCT p.doc_id) AS doc_count,
                COUNT(*) AS page_count,
                MIN(p.doc_id) AS canonical_doc_id,
                (SELECT MIN(p2.page_num) FROM pages p2 WHERE p2.body_hash = p.body_hash AND p2.doc_id = MIN(p.doc_id)),
                MIN(p.sample_text)
            FROM pages p
            WHERE p.body_hash IS NOT NULL
              AND p.kind IN ('text', 'image_only', 'boilerplate_blank')
            GROUP BY p.body_hash
            HAVING COUNT(*) > 1
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS exact_page_clusters (
                exact_hash         TEXT PRIMARY KEY,
                kind               TEXT NOT NULL,
                doc_count          INTEGER NOT NULL,
                page_count         INTEGER NOT NULL,
                canonical_doc_id   INTEGER NOT NULL,
                canonical_page_num INTEGER NOT NULL,
                sample_text        TEXT
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_exact_clusters_counts ON exact_page_clusters(doc_count DESC, page_count DESC)"
        )
        conn.execute("DELETE FROM exact_page_clusters")
        conn.execute(
            """
            INSERT INTO exact_page_clusters(exact_hash, kind, doc_count, page_count, canonical_doc_id, canonical_page_num, sample_text)
            SELECT
                p.exact_hash,
                MIN(p.kind),
                COUNT(DISTINCT p.doc_id) AS doc_count,
                COUNT(*) AS page_count,
                MIN(p.doc_id) AS canonical_doc_id,
                (SELECT MIN(p2.page_num) FROM pages p2 WHERE p2.exact_hash = p.exact_hash AND p2.doc_id = MIN(p.doc_id)),
                MIN(p.sample_text)
            FROM pages p
            WHERE p.exact_hash IS NOT NULL
              AND p.kind IN ('text', 'image_only', 'boilerplate_blank')
            GROUP BY p.exact_hash
            HAVING COUNT(*) > 1
            """
        )

    total_docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    total_pages = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    by_kind = dict(conn.execute("SELECT kind, COUNT(*) FROM pages GROUP BY kind").fetchall())

    # Pages that can be skipped during extraction (redundant copies of already-seen body_hash)
    cluster_stats = conn.execute(
        """
        SELECT
            COUNT(*),
            COALESCE(SUM(page_count), 0),
            COALESCE(SUM(page_count - 1), 0),
            COALESCE(SUM(CASE WHEN doc_count > 1 THEN page_count - 1 ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN kind = 'text' THEN page_count - 1 ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN kind = 'image_only' THEN page_count - 1 ELSE 0 END), 0)
        FROM page_clusters
        """
    ).fetchone()

    top_clusters = [
        {
            "body_hash": r[0],
            "kind": r[1],
            "doc_count": r[2],
            "page_count": r[3],
            "canonical_pdf": r[4],
            "canonical_page": r[5],
            "sample": r[6],
        }
        for r in conn.execute(
            """
            SELECT c.body_hash, c.kind, c.doc_count, c.page_count, d.rel_path, c.canonical_page_num, c.sample_text
            FROM page_clusters c
            JOIN documents d ON d.doc_id = c.canonical_doc_id
            ORDER BY c.doc_count DESC, c.page_count DESC
            LIMIT 30
            """
        ).fetchall()
    ]

    # Whole-document exact duplicates (identical ordered sequence of body_hash across all pages)
    doc_sigs: dict[str, list[tuple[int, str, int]]] = {}
    for doc_id, rel_path, page_count in conn.execute(
        "SELECT doc_id, rel_path, page_count FROM documents WHERE page_count > 0 AND error IS NULL ORDER BY rel_path"
    ).fetchall():
        hashes = [
            r[0] or "blank"
            for r in conn.execute("SELECT body_hash FROM pages WHERE doc_id = ? ORDER BY page_num", (doc_id,)).fetchall()
        ]
        if any(h != "blank" for h in hashes):
            sig = _hash_bytes("|".join(hashes).encode("utf-8"))
            doc_sigs.setdefault(sig, []).append((doc_id, rel_path, page_count))

    exact_doc_groups = [
        {
            "doc_hash": sig,
            "page_count": members[0][2],
            "size": len(members),
            "canonical": members[0][1],
            "members": [m[1] for m in members],
        }
        for sig, members in doc_sigs.items()
        if len(members) > 1
    ]
    exact_doc_groups.sort(key=lambda g: (-g["size"], -g["page_count"], g["canonical"]))

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "db_path": str(DB_PATH.relative_to(ROOT)),
        "total_docs": total_docs,
        "total_pages": total_pages,
        "pages_by_kind": by_kind,
        "exact_doc_duplicate_groups": len(exact_doc_groups),
        "exact_doc_duplicates_removable": sum(g["size"] - 1 for g in exact_doc_groups),
        "duplicate_page_clusters": cluster_stats[0],
        "pages_in_clusters": cluster_stats[1],
        "redundant_pages_removable": cluster_stats[2],
        "redundant_pages_cross_doc": cluster_stats[3],
        "redundant_text_pages": cluster_stats[4],
        "redundant_image_pages": cluster_stats[5],
        "unique_extractable_pages": total_pages - cluster_stats[2] - by_kind.get("blank", 0),
        "exact_doc_groups": exact_doc_groups,
        "top_clusters": top_clusters,
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = summary_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    os.replace(tmp, summary_path)
    return summary


def list_pending_pdfs(conn: sqlite3.Connection, limit: int = 0, force: bool = False) -> list[str]:
    """Return relative paths of PDFs under pdfs/ that are new or changed since last scan."""
    existing = {}
    if not force:
        existing = {r[0]: (r[1], r[2]) for r in conn.execute("SELECT rel_path, file_size, mtime_ns FROM documents")}
    pending = []
    for p in sorted(p for p in PDFS_DIR.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"):
        rel = str(p.relative_to(ROOT))
        st = p.stat()
        if not force and existing.get(rel) == (st.st_size, st.st_mtime_ns):
            continue
        pending.append(rel)
        if limit and len(pending) >= limit:
            break
    return pending


def compare_two_pdfs(rel_a: str, rel_b: str, db_path: Path = DB_PATH) -> dict:
    """Compare two PDFs page-by-page using body_hash (uses SQLite cache when available, falls back to PyMuPDF)."""
    def _pages_for(rel: str) -> list[tuple[int, str, str | None, str | None]]:
        if db_path.is_file():
            conn = sqlite3.connect(str(db_path))
            try:
                row = conn.execute("SELECT doc_id FROM documents WHERE rel_path = ?", (rel,)).fetchone()
                if row:
                    return conn.execute(
                        "SELECT page_num, kind, exact_hash, body_hash FROM pages WHERE doc_id = ? ORDER BY page_num",
                        (row[0],),
                    ).fetchall()
            finally:
                conn.close()
        rec = scan_pdf(rel)
        return [(p[0], p[1], p[5], p[6]) for p in rec["pages"]]

    pa = _pages_for(rel_a)
    pb = _pages_for(rel_b)
    hashes_a = {p[3] for p in pa if p[3]}
    hashes_b = {p[3] for p in pb if p[3]}
    shared_in_a = [p[0] for p in pa if p[3] and p[3] in hashes_b]
    shared_in_b = [p[0] for p in pb if p[3] and p[3] in hashes_a]
    diff_in_a = [p[0] for p in pa if not (p[3] and p[3] in hashes_b)]
    diff_in_b = [p[0] for p in pb if not (p[3] and p[3] in hashes_a)]

    # Positional page indices (1-based) where page i of A differs from page i of B
    diff_pages: list[int] = []
    for i in range(min(len(pa), len(pb))):
        if pa[i][3] != pb[i][3]:
            diff_pages.append(i + 1)
    if len(pa) != len(pb):
        diff_pages.append(min(len(pa), len(pb)) + 1)
    first_pos_diff = diff_pages[0] if diff_pages else None

    ratio_a = round(len(shared_in_a) / max(len(pa), 1), 4)
    ratio_b = round(len(shared_in_b) / max(len(pb), 1), 4)
    if ratio_a >= 0.98 and ratio_b >= 0.98 and len(pa) == len(pb):
        verdict = "exact_duplicate"
    elif ratio_b >= 0.95 and len(pa) > len(pb):
        verdict = "right_subset_of_left"
    elif ratio_a >= 0.95 and len(pb) > len(pa):
        verdict = "left_subset_of_right"
    elif shared_in_a or shared_in_b:
        verdict = "partial_shared_pages"
    else:
        verdict = "distinct"

    return {
        "left": rel_a,
        "right": rel_b,
        "left_pages": len(pa),
        "right_pages": len(pb),
        "shared_in_left": len(shared_in_a),
        "shared_in_right": len(shared_in_b),
        "shared_ratio_left": ratio_a,
        "shared_ratio_right": ratio_b,
        "first_diff_page": first_pos_diff,
        "diff_pages": diff_pages,
        "first_unique_left_page": diff_in_a[0] if diff_in_a else None,
        "first_unique_right_page": diff_in_b[0] if diff_in_b else None,
        "verdict": verdict,
    }


def cmd_run(args: argparse.Namespace) -> None:
    conn = open_db(args.db)
    pending = list_pending_pdfs(conn, limit=args.limit, force=args.force)
    print(f"Pending PDFs to scan: {len(pending)} (workers={args.workers}, db={args.db})", flush=True)
    t0 = time.time()
    batch: list[dict] = []
    done = pages_done = 0

    if pending:
        pending.sort(key=lambda p: -(ROOT / p).stat().st_size)
        with Pool(processes=args.workers) as pool:
            for rec in pool.imap_unordered(scan_pdf, pending, chunksize=1):
                batch.append(rec)
                done += 1
                pages_done += rec["page_count"]
                if len(batch) >= 50:
                    upsert_pdf_records(conn, batch)
                    batch.clear()
                if done % 200 == 0 or done == len(pending):
                    dt = max(time.time() - t0, 0.01)
                    print(f"  {done}/{len(pending)} PDFs | {pages_done:,} pages | {pages_done/dt:.0f} pages/s", flush=True)
        if batch:
            upsert_pdf_records(conn, batch)

    summary = rebuild_clusters(conn, args.summary)
    conn.close()
    dt = time.time() - t0
    print(
        f"Done in {dt:.1f}s: {summary['total_docs']:,} docs, {summary['total_pages']:,} pages, "
        f"{summary['duplicate_page_clusters']:,} dup clusters, "
        f"{summary['redundant_pages_removable']:,} redundant pages "
        f"({100 * summary['redundant_pages_removable'] / max(summary['total_pages'], 1):.1f}%)",
        flush=True,
    )


def cmd_report(args: argparse.Namespace) -> None:
    conn = open_db(args.db)
    summary = rebuild_clusters(conn, args.summary)
    conn.close()
    print(json.dumps({k: v for k, v in summary.items() if k != "top_clusters"}, indent=2))
    print(f"\nTop {args.top} repeated pages:")
    for c in summary["top_clusters"][: args.top]:
        print(f"  {c['doc_count']:4d} docs ({c['page_count']:4d}p) [{c['kind']:17s}] {c['canonical_pdf']}#p{c['canonical_page']}  {(c['sample'] or '')[:70]}")


def cmd_compare(args: argparse.Namespace) -> None:
    print(json.dumps(compare_two_pdfs(args.pdf_a, args.pdf_b, args.db), indent=2))


def main() -> None:
    ap = argparse.ArgumentParser(description="Page-level duplicate detection job (SQLite)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="Scan PDFs and build page-level duplicate clusters in SQLite")
    p_run.add_argument("--workers", type=int, default=8)
    p_run.add_argument("--limit", type=int, default=0, help="Scan at most N pending PDFs (0 = all)")
    p_run.add_argument("--force", action="store_true", help="Re-scan all PDFs ignoring mtime cache")
    p_run.add_argument("--db", type=Path, default=DB_PATH)
    p_run.add_argument("--summary", type=Path, default=SUMMARY_PATH)
    p_run.set_defaults(func=cmd_run)

    p_rep = sub.add_parser("report", help="Rebuild page_clusters and print corpus dedup stats")
    p_rep.add_argument("--top", type=int, default=20)
    p_rep.add_argument("--db", type=Path, default=DB_PATH)
    p_rep.add_argument("--summary", type=Path, default=SUMMARY_PATH)
    p_rep.set_defaults(func=cmd_report)

    p_cmp = sub.add_parser("compare", help="Compare two PDFs page-by-page")
    p_cmp.add_argument("pdf_a")
    p_cmp.add_argument("pdf_b")
    p_cmp.add_argument("--db", type=Path, default=DB_PATH)
    p_cmp.set_defaults(func=cmd_compare)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
