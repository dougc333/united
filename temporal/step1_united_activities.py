"""Temporal activities for step1_united (non-duplicate page stream + Stage 1 PyMuPDF router)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

from temporalio import activity

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT / "src" / "dedup"), str(ROOT / "rsi")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


@activity.defn
def step1_ensure_page_dedup() -> dict:
    """Incrementally hash any new/changed PDFs (including uppercase .PDF) into dedup/page_dedup.db."""
    import page_dedup

    conn = page_dedup.open_db()
    try:
        pending = page_dedup.list_pending_pdfs(conn, limit=0, force=False)
        pages_added = 0
        if pending:
            records = []
            last_beat = 0.0
            for idx, rel in enumerate(pending, 1):
                rec = page_dedup.scan_pdf(rel)
                records.append(rec)
                pages_added += rec["page_count"]
                now = time.time()
                if now - last_beat > 5.0:
                    last_beat = now
                    activity.heartbeat(f"page_dedup:{idx}/{len(pending)}")
            page_dedup.upsert_pdf_records(conn, records)
            page_dedup.rebuild_clusters(conn)
        total_docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        total_pages = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    finally:
        conn.close()

    return {
        "new_pdfs_hashed": len(pending),
        "new_pages_hashed": pages_added,
        "total_docs": total_docs,
        "total_pages": total_pages,
    }


@activity.defn
def step1_sync_dedup(force: bool, limit: int, per_chunk: int) -> dict:
    """Materialize the deduplicated canonical_pages stream (is_canonical_page=1) & chunk manifest."""
    import router

    activity.heartbeat("sync_dedup_stream")
    return router.sync_dedup_stream(force=force, limit=limit, per_chunk=per_chunk)


@activity.defn
def step1_scan_chunk(name: str, manifest_rel: str) -> dict:
    """Scan Stage 1 PyMuPDF geometry metrics on one chunk of canonical non-duplicate pages."""
    import router

    items = router.load_chunk_items(manifest_rel, name)
    last_beat = 0.0

    def beat(done: int, total: int) -> None:
        nonlocal last_beat
        now = time.time()
        if now - last_beat > 5.0:
            last_beat = now
            activity.heartbeat(f"{name}:{done}/{total}")

    res = router.scan_chunk_items(items, heartbeat_cb=beat)
    return {"chunk": name, **res}


@activity.defn
def step1_finalize() -> dict:
    """Ingest existing Docling metadata, build document_routes rollups, and write step1_united_summary.json."""
    import router

    activity.heartbeat("finalize_step1")
    return router.finalize_step1()
