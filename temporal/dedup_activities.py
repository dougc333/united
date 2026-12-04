"""Activities for the duplicate-detection workflow (temporal/dedup_workflow.py). They call src/dedup/dedup_pdfs.py (nothing is
re-implemented here) in a process pool (temporal/dedup_worker.py).

Chunk results go to dedup/chunks/<group-folder>/<name>-<hash of its paths>.json (not committed); a chunk whose file exists is not
fingerprinted again, so a crashed run resumes. The clustering step writes dedup/<group-folder>.json, the result for that group.
"""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from temporalio import activity

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "dedup"))
OUT = ROOT / "dedup"


@activity.defn
def dedup_plan(groups: list[str], limit: int, per_chunk: int, max_bytes: int) -> list[dict]:
    """For each group (all group-NN-* folders when groups is empty): its PDFs split into chunks, biggest PDFs first."""
    import dedup_pdfs as D
    nums = groups or sorted(p.name.split("-")[1] for p in ROOT.glob("group-*") if (p / "files.txt").exists())
    plan = []
    for g in nums:
        name, paths = D.group_paths(g, limit or None)
        sized = sorted(((p, (ROOT / p).stat().st_size if (ROOT / p).exists() else 0) for p in paths), key=lambda x: -x[1])
        chunks, cur, size = [], [], 0
        for p, b in sized:
            if cur and (len(cur) >= per_chunk or size + b > max_bytes):
                chunks.append(cur)
                cur, size = [], 0
            cur.append(p)
            size += b
        if cur:
            chunks.append(cur)
        plan.append({"group": name, "chunks": [{"name": f"c{i:03d}", "paths": c} for i, c in enumerate(chunks)]})
    return plan


@activity.defn
def dedup_chunk(group: str, name: str, paths: list[str], force: bool) -> dict:
    """Fingerprint the PDFs of one chunk and write its file. Reuses an existing file unless force."""
    import dedup_pdfs as D
    d = OUT / "chunks" / group
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{name}-{hashlib.sha1(chr(0).join(paths).encode()).hexdigest()[:8]}.json"
    reused = f.exists() and not force
    if reused:
        recs = json.loads(f.read_text())
    else:
        last = [0.0]

        def beat() -> None:   # heartbeat after a page, at most every 10 s, so a dead worker is noticed within the heartbeat timeout
            if time.time() - last[0] > 10:
                last[0] = time.time()
                activity.heartbeat()
        D.PAGE_HOOK = beat
        try:
            recs = []
            for p in paths:
                recs.append(D.fingerprint(p))
                beat()
        finally:
            D.PAGE_HOOK = None
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(recs))
        os.replace(tmp, f)
    return {"file": f"{group}/{f.name}", "pdfs": len(recs), "errors": sum("error" in r for r in recs), "reused": reused}


@activity.defn
def dedup_cluster(group: str, files: list[str], out: str) -> dict:
    """Cluster the records of the group's chunk files into duplicate groups and write dedup/<group>.json."""
    import dedup_pdfs as D
    recs = [r for name in files for r in json.loads((OUT / "chunks" / name).read_text())]
    res = D.cluster(recs)
    res["errors"] = sum("error" in r for r in recs)
    res["records"] = sorted(recs, key=lambda r: r["path"])
    dest = Path(out) if out else OUT
    dest.mkdir(parents=True, exist_ok=True)
    tmp = dest / f"{group}.json.tmp"
    tmp.write_text(json.dumps(res, indent=1))
    os.replace(tmp, dest / f"{group}.json")
    return {"group": group, "pdfs": res["pdfs"], "errors": res["errors"], "duplicate_groups": res["duplicate_groups"],
            "duplicates_removable": res["duplicates_removable"], "by_signal": res["by_signal"]}


@activity.defn
def dedup_cluster_all(files: list[str], out: str) -> dict:
    """Same clustering across ALL scanned groups together (duplicates between groups) -> dedup/_all.json."""
    import dedup_pdfs as D
    recs = [r for name in files for r in json.loads((OUT / "chunks" / name).read_text())]
    res = D.cluster(recs)
    res["errors"] = sum("error" in r for r in recs)
    dest = Path(out) if out else OUT
    dest.mkdir(parents=True, exist_ok=True)
    tmp = dest / "_all.json.tmp"
    tmp.write_text(json.dumps(res, indent=1))
    os.replace(tmp, dest / "_all.json")
    return {"pdfs": res["pdfs"], "duplicate_groups": res["duplicate_groups"], "duplicates_removable": res["duplicates_removable"],
            "by_signal": res["by_signal"]}
