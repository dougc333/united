"""Temporal activities for page-level duplicate detection (src/dedup/page_dedup.py)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

from temporalio import activity

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "dedup"))


@activity.defn
def page_dedup_plan(limit: int, per_chunk: int, force: bool) -> list[dict]:
    """List pending/changed PDFs under pdfs/ split into size-sorted chunks for page-level hashing."""
    import page_dedup

    conn = page_dedup.open_db()
    try:
        pending = page_dedup.list_pending_pdfs(conn, limit=limit, force=force)
    finally:
        conn.close()
    sized = sorted(
        ((p, (ROOT / p).stat().st_size if (ROOT / p).exists() else 0) for p in pending),
        key=lambda item: -item[1],
    )
    chunks = []
    step = max(per_chunk, 1)
    for i in range(0, len(sized), step):
        batch = [p for p, _ in sized[i : i + step]]
        chunks.append({"name": f"p{i // step:04d}", "paths": batch})
    return chunks


@activity.defn
def page_dedup_chunk(name: str, paths: list[str]) -> dict:
    """Hash every page in one chunk of PDFs and commit results to dedup/page_dedup.db."""
    import page_dedup

    records = []
    pages_total = 0
    errors = 0
    last_beat = 0.0
    for p in paths:
        rec = page_dedup.scan_pdf(p)
        records.append(rec)
        pages_total += rec["page_count"]
        if rec["error"]:
            errors += 1
        now = time.time()
        if now - last_beat > 10:
            last_beat = now
            activity.heartbeat(f"{name}:{len(records)}/{len(paths)}")

    conn = page_dedup.open_db()
    try:
        page_dedup.upsert_pdf_records(conn, records)
    finally:
        conn.close()
    return {"chunk": name, "pdfs": len(records), "pages": pages_total, "errors": errors}


@activity.defn
def page_dedup_finalize() -> dict:
    """Materialize page_clusters and exact_page_clusters in dedup/page_dedup.db and write summary JSON."""
    import page_dedup

    conn = page_dedup.open_db()
    try:
        summary = page_dedup.rebuild_clusters(conn)
    finally:
        conn.close()
    return {k: v for k, v in summary.items() if k != "top_clusters"}
