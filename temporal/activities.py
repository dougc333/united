import json
import time

from temporalio import activity

import categories as C


@activity.defn
def list_files(group: str) -> list[str]:
    return C.harness(group).files()


@activity.defn
def process_pdf(group: str, rel: str) -> dict:
    ht = C.harness(group)
    rec = ht.run_pdf(ht.ROOT / rel)
    out = ht.OUT / "temporal" / f"{ht.stem(ht.ROOT / rel)}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, default=list))
    return {"stem": rec["stem"], "pages": rec["pages"], "ok": not rec["errors"],
            "wall_s": (rec.get("timing") or {}).get("wall_s"), "error": (rec["errors"] or [""])[0][:200]}


@activity.defn
def finalize(group: str) -> dict:
    """Write processing-times.* (when the group's harness supports it) and rebuild qc-result.json."""
    import subprocess
    import sys
    ht = C.harness(group)
    files = ht.files()
    recs = [json.loads((ht.OUT / "temporal" / f"{ht.stem(ht.ROOT / r)}.json").read_text()) for r in files]
    if hasattr(ht, "write_timing"):
        ht.write_timing(recs, 8, sum((r.get("timing") or {}).get("wall_s", 0) for r in recs) / 8)
    base = C.ROOT / group
    subprocess.run([sys.executable, "src/qc.py", "build"], cwd=base, check=True, capture_output=True)
    subprocess.run([sys.executable, "src/build_review.py"], cwd=base, check=True, capture_output=True)
    return C.read_qc(group)
