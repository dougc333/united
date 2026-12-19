"""Temporal activities for duplicate PDF detection (src/dedup/dedup.py)."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

from temporalio import activity

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "dedup"))
DEDUP_ROOT = ROOT / "dedup"


def _atomic_write_json(path: Path, payload: object, indent: int | None = None) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=indent))
    os.replace(tmp, path)


@activity.defn
def dedup_plan(groups: list[str], limit: int, per_chunk: int, max_bytes: int) -> list[dict]:
    """Split PDFs under pdfs/ into size-bounded chunks, largest files first."""
    all_pdfs = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "pdfs").rglob("*.pdf"))
    if groups:
        prefixes = tuple(groups)
        all_pdfs = [p for p in all_pdfs if any(tok in p for tok in prefixes)]
    if limit:
        all_pdfs = all_pdfs[:limit]

    sized = sorted(
        ((p, (ROOT / p).stat().st_size if (ROOT / p).exists() else 0) for p in all_pdfs),
        key=lambda item: -item[1],
    )
    chunks, batch, batch_bytes = [], [], 0
    for path, size in sized:
        if batch and (len(batch) >= per_chunk or batch_bytes + size > max_bytes):
            chunks.append(batch)
            batch, batch_bytes = [], 0
        batch.append(path)
        batch_bytes += size
    if batch:
        chunks.append(batch)
    return [{"group": "pdfs", "chunks": [{"name": f"c{i:03d}", "paths": c} for i, c in enumerate(chunks)]}]


@activity.defn
def dedup_chunk(group: str, name: str, paths: list[str], force: bool) -> dict:
    """Fingerprint one chunk of PDFs (resumable via cached chunk JSON)."""
    import dedup

    directory = DEDUP_ROOT / "chunks" / group
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1("\0".join(paths).encode()).hexdigest()[:8]
    target = directory / f"{name}-{digest}.json"
    reused = target.exists() and not force

    if reused:
        records = json.loads(target.read_text())
    else:
        last_beat = 0.0

        def heartbeat() -> None:
            nonlocal last_beat
            now = time.time()
            if now - last_beat > 10:
                last_beat = now
                activity.heartbeat()

        dedup.PAGE_HOOK = heartbeat
        try:
            records = []
            for p in paths:
                records.append(dedup.fingerprint(p))
                heartbeat()
        finally:
            dedup.PAGE_HOOK = None
        _atomic_write_json(target, records)

    return {
        "file": f"{group}/{target.name}",
        "pdfs": len(records),
        "errors": sum("error" in r for r in records),
        "reused": reused,
    }


@activity.defn
def dedup_cluster(group: str, files: list[str], out: str) -> dict:
    """Cluster one group's fingerprinted PDFs and write dedup/<group>.json."""
    import dedup

    records = [r for name in files for r in json.loads((DEDUP_ROOT / "chunks" / name).read_text())]
    result = dedup.cluster(records)
    result["errors"] = sum("error" in r for r in records)
    result["records"] = sorted(records, key=lambda r: r["path"])

    dest = Path(out) if out else DEDUP_ROOT
    dest.mkdir(parents=True, exist_ok=True)
    _atomic_write_json(dest / f"{group}.json", result, indent=1)
    return {
        "group": group,
        "pdfs": result["pdfs"],
        "errors": result["errors"],
        "duplicate_groups": result["duplicate_groups"],
        "duplicates_removable": result["duplicates_removable"],
        "by_signal": result["by_signal"],
    }


@activity.defn
def dedup_cluster_all(files: list[str], out: str) -> dict:
    """Cluster fingerprinted PDFs across all groups and write dedup/_all.json."""
    import dedup

    records = [r for name in files for r in json.loads((DEDUP_ROOT / "chunks" / name).read_text())]
    result = dedup.cluster(records)
    result["errors"] = sum("error" in r for r in records)

    dest = Path(out) if out else DEDUP_ROOT
    dest.mkdir(parents=True, exist_ok=True)
    _atomic_write_json(dest / "_all.json", result, indent=1)
    return {
        "pdfs": result["pdfs"],
        "duplicate_groups": result["duplicate_groups"],
        "duplicates_removable": result["duplicates_removable"],
        "by_signal": result["by_signal"],
    }


# ------------------------------------------------------------------ page-level dedup activities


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
    for i in range(0, len(sized), max(per_chunk, 1)):
        batch = [p for p, _ in sized[i : i + max(per_chunk, 1)]]
        chunks.append({"name": f"p{i // max(per_chunk, 1):04d}", "paths": batch})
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
    """Materialize page_clusters table in dedup/page_dedup.db and write dedup/page_dedup_summary.json."""
    import page_dedup

    conn = page_dedup.open_db()
    try:
        summary = page_dedup.rebuild_clusters(conn)
    finally:
        conn.close()
    return {k: v for k, v in summary.items() if k != "top_clusters"}
