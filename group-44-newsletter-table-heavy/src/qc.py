"""Per-document approval files and qc-result.json (with provenance) for this group.

    python qc.py build            # re-run the harness on every PDF, compute provenance, write qc-result.json
    python qc.py refresh          # merge the current approvals/*.approval.json into qc-result.json (fast)
    python qc.py ingest EXPORT    # write approval files from a review-page "Export approvals" JSON, then refresh

Files (all under the group folder):
  flags/<pdf>.flags.json          one per document with error flags drawn on the review page: page, bounding box in
                                  PDF points, error type, note, resolved, reviewer, time
  approvals/<pdf>.approval.json   one per document: which pages a reviewer approved, with the page-HTML hash,
                                  time and reviewer, plus the hashes of the source PDF, harness and spec at save time
  qc-result.json                  one record per document: provenance, harness result, approval status
  out/qc-base.json                cached harness results + provenance used by `refresh`

An approval is valid only while the page's HTML hash is unchanged. Changed pages are reported as stale and do not
count as approved.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import pymupdf

import harness_text as ht

BASE, ROOT = ht.BASE, ht.ROOT
APPROVALS = BASE / "approvals"
FLAGS = BASE / "flags"
QC = BASE / "qc-result.json"
BASE_CACHE = ht.OUT / "qc-base.json"
MANIFEST = ROOT / "manifest.csv"
SCHEMA = "qc-result/1"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False))
    os.replace(tmp, path)


def manifest_urls() -> dict[str, dict]:
    if not MANIFEST.exists():
        return {}
    with open(MANIFEST, newline="") as f:
        return {r["path"]: r for r in csv.DictReader(f)}


def harness_info() -> dict:
    return {"file": "src/harness_text.py", "sha256": sha256(ht.BASE / "src" / "harness_text.py"),
            "pymupdf": pymupdf.__version__, "python": platform.python_version()}


# --------------------------------------------------------------------------- build (slow part)
def doc_record(rel: str, manifest: dict, harness: dict) -> dict:
    pdf = ROOT / rel
    stem = ht.doc_id(pdf)
    rec = ht.run_pdf(pdf)                          # renders html, writes the draft spec if missing, checks it
    doc, pages = ht.process(pdf)
    hashes, ocr = {}, []
    for pno, page, data in pages:
        if data["needs_ocr"]:
            ocr.append(pno)
        else:
            hashes[str(pno)] = ht.page_hash(ht.review_body(page, pno, data, stem))
    meta = doc.metadata
    doc.close()
    spec = ht.SPECS / f"{stem}.json"
    html_out = ht.OUT / "html" / f"{stem}.html"
    st = pdf.stat()
    m = manifest.get(str(pdf), {})
    spec_json = json.loads(spec.read_text()) if spec.exists() else {}
    return {
        "document_id": stem,
        "source": rel,
        "provenance": {
            "source_url": m.get("url"),
            "source_download_status": m.get("status"),
            "source_sha256": sha256(pdf),
            "source_bytes": st.st_size,
            "source_modified": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds"),
            "pdf_metadata": {k: meta.get(k) for k in ("producer", "creator", "creationDate", "modDate", "title")},
            "pages": rec["pages"],
            "harness_sha256": harness["sha256"],
            "spec": {"file": str(spec.relative_to(BASE)), "sha256": sha256(spec) if spec.exists() else None,
                     "status": spec_json.get("status")},
            "html": {"file": str(html_out.relative_to(BASE)), "sha256": sha256(html_out) if html_out.exists() else None},
            "processed_at": now(),
            "processing_time": rec["timing"],
        },
        "harness_result": {
            "status": "fail" if rec["errors"] else "pass", "errors": rec["errors"][:20],
            "min_word_recall": round(rec["min_recall"], 4), "min_word_precision": round(rec["min_precision"], 4),
            "min_word_order": round(rec["min_order"], 4), "blocks": rec["blocks"], "images": rec["images"],
            "ocr_pages": rec["ocr_pages"], "blank_pages": rec["blank_pages"], "rtl_pages": rec["rtl_pages"], "two_column_pages": rec["column_pages"],
            "character_metric_pages": rec["character_metric_pages"],
        },
        "page_hashes": hashes,
        "ocr_pages": ocr,
    }


def build() -> None:
    import multiprocessing as mp
    manifest, harness = manifest_urls(), harness_info()
    with mp.Pool(8) as pool:                       # arguments are passed explicitly: workers do not inherit globals
        docs = pool.starmap(doc_record, [(rel, manifest, harness) for rel in ht.files()])
    write_json(BASE_CACHE, {"built_at": now(), "harness": harness, "documents": docs})
    refresh()


# --------------------------------------------------------------------------- approvals + qc-result.json
def approval_path(stem: str) -> Path:
    return APPROVALS / f"{stem}.approval.json"


def load_approval(stem: str) -> dict:
    p = approval_path(stem)
    return json.loads(p.read_text()) if p.exists() else {"pages": {}}


def save_approval(stem: str, pages: dict, base_doc: dict, harness: dict) -> dict:
    """Write approvals/<stem>.approval.json for the whole document (replaces its previous state)."""
    clean = {}
    for pno, a in pages.items():
        if str(pno).isdigit() and isinstance(a, dict) and isinstance(a.get("hash"), str):
            clean[str(int(pno))] = {"hash": a["hash"][:64], "approved_at": str(a.get("approved_at") or now())[:40],
                                    "reviewer": (str(a["reviewer"])[:80] if a.get("reviewer") else None)}
    rec = {"document_id": stem, "source": base_doc["source"], "updated_at": now(),
           "source_sha256": base_doc["provenance"]["source_sha256"], "harness_sha256": harness["sha256"],
           "spec_sha256": base_doc["provenance"]["spec"]["sha256"], "pages": dict(sorted(clean.items(), key=lambda kv: int(kv[0])))}
    if clean or approval_path(stem).exists():
        write_json(approval_path(stem), rec)
    return rec


def flags_path(stem: str) -> Path:
    return FLAGS / f"{stem}.flags.json"


def load_flags(stem: str) -> list[dict]:
    p = flags_path(stem)
    return json.loads(p.read_text())["flags"] if p.exists() else []


FLAG_FIELDS = ("id", "page", "bbox_pdf", "type", "note", "resolved", "created_at", "reviewer", "html_hash")


def save_flags(stem: str, flags: list, base_doc: dict, harness: dict) -> dict:
    """Write flags/<stem>.flags.json (the document's whole flag list). bbox_pdf is [x0, y0, x1, y1] in PDF points,
    origin top-left, the same coordinates PyMuPDF uses."""
    clean = []
    for f in flags[:500]:
        try:
            bb = [round(float(v), 1) for v in f["bbox_pdf"]][:4]
            if len(bb) != 4 or not str(f["id"]):
                continue
            clean.append({"id": str(f["id"])[:40], "page": int(f["page"]), "bbox_pdf": bb, "type": str(f.get("type") or "")[:40],
                          "note": str(f.get("note") or "")[:2000], "resolved": bool(f.get("resolved")),
                          "created_at": str(f.get("created_at") or now())[:40],
                          "reviewer": (str(f["reviewer"])[:80] if f.get("reviewer") else None),
                          "html_hash": (str(f["html_hash"])[:64] if f.get("html_hash") else None)})
            if f.get("side") == "html":      # box drawn on the extracted-HTML pane: CSS px in the page's HTML at 100% zoom
                clean[-1].update({"side": "html", "bbox_html": [round(float(v), 1) for v in f["bbox_html"]][:4],
                                  "html_text": str(f.get("html_text") or "")[:400]})
        except (KeyError, TypeError, ValueError):
            continue
    rec = {"document_id": stem, "source": base_doc["source"], "updated_at": now(),
           "source_sha256": base_doc["provenance"]["source_sha256"], "harness_sha256": harness["sha256"],
           "flags": sorted(clean, key=lambda f: (f["page"], f["created_at"]))}
    if clean or flags_path(stem).exists():
        write_json(flags_path(stem), rec)
    return rec


def flag_summary(doc: dict) -> dict:
    fl = load_flags(doc["document_id"])
    open_ = [f for f in fl if not f["resolved"]]
    by_type: dict[str, int] = {}
    for f in open_:
        by_type[f["type"] or "(no type)"] = by_type.get(f["type"] or "(no type)", 0) + 1
    return {"flags_file": str(flags_path(doc["document_id"]).relative_to(BASE)) if flags_path(doc["document_id"]).exists() else None,
            "total": len(fl), "open": len(open_), "resolved": len(fl) - len(open_), "open_by_type": by_type,
            "pages_with_open_flags": sorted({f["page"] for f in open_})}


def approval_summary(doc: dict, appr: dict) -> dict:
    hashes = doc["page_hashes"]
    valid = sorted(int(p) for p, a in appr["pages"].items() if hashes.get(p) == a["hash"])
    stale = sorted(int(p) for p, a in appr["pages"].items() if p in hashes and hashes[p] != a["hash"])
    n = len(hashes)
    status = "approved" if n and len(valid) == n else "partially-approved" if valid else "pending"
    times = [a["approved_at"] for p, a in appr["pages"].items() if int(p) in valid]
    return {"status": status, "approvable_pages": n, "approved_pages": len(valid), "stale_pages": stale,
            "unapproved_pages": sorted(int(p) for p in hashes if int(p) not in valid),
            "pages_without_html_needing_ocr": doc["ocr_pages"],
            "approval_file": str(approval_path(doc["document_id"]).relative_to(BASE)) if approval_path(doc["document_id"]).exists() else None,
            "first_approved_at": min(times) if times else None, "last_approved_at": max(times) if times else None,
            "reviewers": sorted({a["reviewer"] for p, a in appr["pages"].items() if int(p) in valid and a.get("reviewer")})}


def refresh() -> dict:
    base = json.loads(BASE_CACHE.read_text())
    out_docs, tot = [], {"approved": 0, "partially-approved": 0, "pending": 0}
    for d in base["documents"]:
        s = approval_summary(d, load_approval(d["document_id"]))
        tot[s["status"]] += 1
        rec = {k: v for k, v in d.items() if k not in ("page_hashes", "ocr_pages")}
        rec["approval"] = s
        rec["review_flags"] = flag_summary(d)
        # an approved page that still has an open error flag needs a second look
        valid = {int(p) for p, a in load_approval(d["document_id"])["pages"].items() if d["page_hashes"].get(p) == a["hash"]}
        rec["approval"]["approved_pages_with_open_flags"] = sorted(set(rec["review_flags"]["pages_with_open_flags"]) & valid)
        out_docs.append(rec)
    n_app = sum(d["approval"]["approvable_pages"] for d in out_docs)
    result = {
        "schema": SCHEMA, "group": BASE.name, "generated_at": now(), "base_built_at": base["built_at"],
        "harness": base["harness"],
        "summary": {"documents": len(out_docs), "pages": sum(d["provenance"]["pages"] for d in out_docs),
                    "approvable_pages": n_app, "approved_pages": sum(d["approval"]["approved_pages"] for d in out_docs),
                    "documents_approved": tot["approved"], "documents_partially_approved": tot["partially-approved"],
                    "documents_pending": tot["pending"],
                    "harness_pass": sum(d["harness_result"]["status"] == "pass" for d in out_docs),
                    "flags_total": sum(d["review_flags"]["total"] for d in out_docs),
                    "flags_open": sum(d["review_flags"]["open"] for d in out_docs),
                    "documents_with_open_flags": sum(d["review_flags"]["open"] > 0 for d in out_docs)},
        "documents": out_docs,
    }
    write_json(QC, result)
    return result


def ingest(path: Path) -> None:
    """Turn a review-page export ({approvals: [{pdf, page, hash, approved_at, reviewer}]}) into per-document files."""
    base = json.loads(BASE_CACHE.read_text())
    docs = {d["document_id"]: d for d in base["documents"]}
    by: dict[str, dict] = {}
    for a in json.loads(path.read_text()).get("approvals", []):
        if a.get("pdf") in docs:
            by.setdefault(a["pdf"], {})[str(a["page"])] = {"hash": a["hash"], "approved_at": a.get("approved_at"),
                                                           "reviewer": a.get("reviewer")}
    for stem, pages in by.items():
        save_approval(stem, pages, docs[stem], base["harness"])
    r = refresh()
    print(f"wrote {len(by)} approval file(s); qc-result.json: {r['summary']}")


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build":
        build()
    elif cmd == "refresh":
        refresh()
    elif cmd == "ingest" and len(sys.argv) > 2:
        ingest(Path(sys.argv[2]))
        return 0
    else:
        print(__doc__)
        return 2
    print(json.dumps(json.loads(QC.read_text())["summary"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
