"""Temporal activities for the PDF feature-scan workflow (src/make_60_groups/scan.py)."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

from temporalio import activity

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "make_60_groups"))
CHUNKS_ROOT = ROOT / "scan-chunks"


def _chunk_dir(all_pages: bool) -> Path:
    return CHUNKS_ROOT / ("all" if all_pages else "sample")


def _chunk_file(directory: Path, name: str, paths: list[str]) -> Path:
    digest = hashlib.sha1("\0".join(paths).encode()).hexdigest()[:8]
    return directory / f"{name}-{digest}.json"


def _atomic_write_json(path: Path, payload: object) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload))
    os.replace(tmp, path)


@activity.defn
def scan_list(limit: int, per_chunk: int, max_bytes: int, only: str) -> list[dict]:
    """Pack PDFs into size-bounded chunks, largest files first."""
    import scan

    sized = sorted(
        ((p, os.path.getsize(p)) for p in scan.pdf_paths(limit or None) if only in p),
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
    return [{"name": f"c{i:04d}", "paths": c} for i, c in enumerate(chunks)]


@activity.defn
def scan_chunk(all_pages: bool, name: str, paths: list[str], timeout: int, force: bool) -> dict:
    """Scan one chunk of PDFs (resumable via cached chunk JSON)."""
    import scan

    directory = _chunk_dir(all_pages)
    directory.mkdir(parents=True, exist_ok=True)
    target = _chunk_file(directory, name, paths)
    reused = target.exists() and not force

    if reused:
        records = json.loads(target.read_text())
    else:
        scan._init(all_pages, timeout)
        last_beat = 0.0

        def heartbeat() -> None:
            nonlocal last_beat
            now = time.time()
            if now - last_beat > 10:
                last_beat = now
                activity.heartbeat()

        scan.PAGE_HOOK = heartbeat
        try:
            records = []
            for p in paths:
                records.append(scan.scan(p))
                heartbeat()
        finally:
            scan.PAGE_HOOK = None
        _atomic_write_json(target, records)

    return {
        "file": target.name,
        "pdfs": len(records),
        "errors": [r["path"] for r in records if "error" in r],
        "reused": reused,
    }


@activity.defn
def scan_merge(all_pages: bool, files: list[str], out: str, overwrite: bool) -> dict:
    """Merge chunk files into similar_harness_features.json (later chunks override retries)."""
    import scan

    directory = _chunk_dir(all_pages)
    by_path = {}
    for name in files:
        for rec in json.loads((directory / name).read_text()):
            by_path[rec["path"]] = rec
    records = sorted(by_path.values(), key=lambda r: r["path"])

    dest = Path(out) if out else scan.OUT
    if dest.exists() and not all_pages and not overwrite:
        existing = json.loads(dest.read_text())
        if any(r.get("feat") and len(r["feat"]) > len(r["sampled"]) for r in existing):
            raise ValueError(f"{dest} already holds all-pages data; pass overwrite=True or a separate out path")

    _atomic_write_json(dest, records)
    return {"out": str(dest), "pdfs": len(records), "errors": sum("error" in r for r in records)}
