"""Activities for the feature-scan workflow (temporal/scan_workflow.py). They call src/make_60_groups/similar_harness_scan.py
(nothing is re-implemented here). Run by temporal/scan_worker.py in a process pool, so scan()'s signal.alarm timeout works.

Chunk results are written to scan-chunks/<all|sample>/<name>-<hash of its paths>.json; a chunk whose file exists is not scanned again,
so a crashed or restarted run resumes where it stopped. The merge writes the single output file (similar_harness_features.json).
"""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from temporalio import activity

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "make_60_groups"))
CHUNKS = ROOT / "scan-chunks"


def chunk_dir(all_pages: bool) -> Path:
    return CHUNKS / ("all" if all_pages else "sample")


@activity.defn
def scan_list(limit: int, per_chunk: int, max_bytes: int, only: str) -> list[dict]:
    """All PDFs split into chunks of at most per_chunk PDFs / max_bytes, biggest PDFs first (so the long chunks start early)."""
    import similar_harness_scan as S
    sized = sorted(((p, os.path.getsize(p)) for p in S.pdf_paths(limit or None) if only in p), key=lambda x: -x[1])
    chunks, cur, size = [], [], 0
    for p, b in sized:
        if cur and (len(cur) >= per_chunk or size + b > max_bytes):
            chunks.append(cur)
            cur, size = [], 0
        cur.append(p)
        size += b
    if cur:
        chunks.append(cur)
    return [{"name": f"c{i:04d}", "paths": c} for i, c in enumerate(chunks)]


@activity.defn
def scan_chunk(all_pages: bool, name: str, paths: list[str], timeout: int, force: bool) -> dict:
    """Scan the PDFs of one chunk and write its file. Reuses an existing file unless force. Returns the file name and the paths that errored."""
    import similar_harness_scan as S
    d = chunk_dir(all_pages)
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{name}-{hashlib.sha1(chr(0).join(paths).encode()).hexdigest()[:8]}.json"
    reused = f.exists() and not force
    if reused:
        recs = json.loads(f.read_text())
    else:
        S._init(all_pages, timeout)
        last = [0.0]

        def beat() -> None:   # heartbeat after a page, at most every 10 s, so a dead worker is noticed within the heartbeat timeout
            if time.time() - last[0] > 10:
                last[0] = time.time()
                activity.heartbeat()
        S.PAGE_HOOK = beat
        try:
            recs = []
            for p in paths:
                recs.append(S.scan(p))
                beat()
        finally:
            S.PAGE_HOOK = None
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(recs))
        os.replace(tmp, f)
    return {"file": f.name, "pdfs": len(recs), "errors": [r["path"] for r in recs if "error" in r], "reused": reused}


@activity.defn
def scan_merge(all_pages: bool, files: list[str], out: str, overwrite: bool) -> dict:
    """Combine the chunk files (later files replace earlier records of the same PDF, which is how retries win) into the output file."""
    import similar_harness_scan as S
    d = chunk_dir(all_pages)
    by = {}
    for name in files:
        for r in json.loads((d / name).read_text()):
            by[r["path"]] = r
    recs = sorted(by.values(), key=lambda r: r["path"])
    dest = Path(out) if out else S.OUT
    if dest.exists() and not all_pages and not overwrite:
        if any(r.get("feat") and len(r["feat"]) > len(r["sampled"]) for r in json.loads(dest.read_text())):
            raise ValueError(f"{dest} holds all-pages data; a 3-page run would overwrite it (pass overwrite or another out)")
    tmp = dest.with_name(dest.name + ".tmp")
    tmp.write_text(json.dumps(recs))
    os.replace(tmp, dest)
    return {"out": str(dest), "pdfs": len(recs), "errors": sum("error" in r for r in recs)}
