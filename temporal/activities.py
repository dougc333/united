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
def qc_doc(group: str, rel: str) -> str:
    """QC for one PDF: provenance + page hashes (qc.doc_record) and the review-page rows/images (build_review.build_doc).
    The harness result saved by process_pdf is reused instead of re-running run_pdf, so each PDF is parsed twice, not four times."""
    qc, br, ht = C.load_group(group)
    pdf = ht.ROOT / rel
    stem = ht.stem(pdf)
    saved = json.loads((ht.OUT / "temporal" / f"{stem}.json").read_text())
    real, ht.run_pdf = ht.run_pdf, lambda p, write=True: saved
    try:
        record = qc.doc_record(rel, qc.manifest_urls(), qc.harness_info())
        review = br.build_doc(rel)
    finally:
        ht.run_pdf = real
    d = ht.OUT / "qc"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{stem}.qc.json").write_text(json.dumps(record, default=list))
    (d / f"{stem}.review.json").write_text(json.dumps(review, default=list))
    return stem


@activity.defn
def qc_aggregate(group: str) -> dict:
    """Merge the per-document QC files: processing-times.*, out/qc-base.json + qc-result.json (approvals merged in), review.html."""
    qc, br, ht = C.load_group(group)
    files = ht.files()
    stems = [ht.stem(ht.ROOT / r) for r in files]
    if hasattr(ht, "write_timing"):
        recs = [json.loads((ht.OUT / "temporal" / f"{s}.json").read_text()) for s in stems]
        ht.write_timing(recs, 8, sum((r.get("timing") or {}).get("wall_s", 0) for r in recs) / 8)
    docs = [json.loads((ht.OUT / "qc" / f"{s}.qc.json").read_text()) for s in stems]
    qc.write_json(qc.BASE_CACHE, {"built_at": qc.now(), "harness": qc.harness_info(), "documents": docs})
    qc.refresh()
    br.assemble([json.loads((ht.OUT / "qc" / f"{s}.review.json").read_text()) for s in stems])
    return C.read_qc(group)
