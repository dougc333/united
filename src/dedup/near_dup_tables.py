#!/usr/bin/env python3
"""Compute 5-word shingle near-duplicate similarity across all `tables`-only PDF duplicate groups.

Uses the 192 `tables`-only duplicate groups (797 PDFs) from duplicate-groups.csv as the input set.
Reads extracted text from `<group>/out/qc/<stem>.review.json` when available (pure stdlib, fast),
falling back to PyMuPDF (`bin/py src/dedup/near_dup_tables.py`) for any remaining PDFs.

Classifies each `tables`-only group and member against the longest (canonical) PDF in the group:
  - near_dup_shingles:    5-word shingle Jaccard >= 0.70 (near-identical document text)
  - partial_overlap:      containment >= 0.70 and Jaccard < 0.70 (shared sections + distinct pages)
  - tables_only_distinct: Jaccard < 0.70 and containment < 0.70 (distinct documents sharing a table)

Writes dedup/near-dup-pdfs.json (consumed by table-review/server.py /api/dups and #/duplicates).

Usage:
    python3 src/dedup/near_dup_tables.py          # uses cached out/qc/*.review.json text
    bin/py src/dedup/near_dup_tables.py           # also reads remaining PDFs via PyMuPDF
"""
from __future__ import annotations

import csv
import html
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DUP_CSV = ROOT / "duplicate-groups.csv"
LAYOUTS_JSON = ROOT / "pdf-layouts.json"
OUT_FILE = ROOT / "dedup" / "near-dup-pdfs.json"

TAG_RE = re.compile(r"<[^>]+>")
WORD_RE = re.compile(r"[a-z0-9]+")


def text_to_shingles(text: str, k: int = 5) -> set[str]:
    words = WORD_RE.findall(text.lower())
    if len(words) < k:
        return set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def load_pdf_text(group: str, rel_path: str) -> tuple[str, str]:
    """Return (text, source_kind) from out/qc/<stem>.review.json or PyMuPDF fallback."""
    stem = Path(rel_path).stem
    rj = ROOT / group / "out" / "qc" / f"{stem}.review.json"
    if rj.is_file():
        try:
            data = json.loads(rj.read_text(encoding="utf-8"))
            parts = []
            for row in data.get("rows") or []:
                if len(row) >= 2 and isinstance(row[1], str):
                    parts.append(html.unescape(TAG_RE.sub(" ", row[1])))
            txt = " ".join(parts)
            if txt.strip():
                return txt, "review_json"
        except Exception:  # noqa: BLE001
            pass

    pdf_path = ROOT / rel_path
    if pdf_path.is_file():
        try:
            import pymupdf

            with pymupdf.open(pdf_path) as doc:
                txt = "\n".join(pg.get_text("text") for pg in doc)
            if txt.strip():
                return txt, "pymupdf"
        except Exception:  # noqa: BLE001
            pass

    return "", "missing"


def classify(jaccard: float, containment: float) -> str:
    if jaccard >= 0.70:
        return "near_dup_shingles"
    if containment >= 0.70:
        return "partial_overlap"
    return "tables_only_distinct"


def main() -> None:
    page_counts: dict[str, int] = {}
    if LAYOUTS_JSON.exists():
        for r in json.loads(LAYOUTS_JSON.read_text(encoding="utf-8")):
            if r.get("path"):
                page_counts[r["path"]] = int(r.get("pages") or 0)

    groups: dict[str, dict] = {}
    with DUP_CSV.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("signals") != "tables":
                continue
            key = f"exact/{r['group']}/{r['dup_id']}"
            g = groups.setdefault(key, {"key": key, "group": r["group"], "dup_id": r["dup_id"], "members": []})
            g["members"].append({
                "path": r["path"].strip(),
                "pages": page_counts.get(r["path"].strip(), 0),
                "orig_canonical": r.get("is_canonical") == "True",
            })

    shingle_cache: dict[tuple[str, str], tuple[set[str], str]] = {}

    def get_shingles(group: str, path: str) -> tuple[set[str], str]:
        ck = (group, path)
        if ck not in shingle_cache:
            txt, src = load_pdf_text(group, path)
            shingle_cache[ck] = (text_to_shingles(txt), src)
        return shingle_cache[ck]

    out_groups: dict[str, dict] = {}
    summary_counts: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()

    for key, g in sorted(groups.items()):
        members = g["members"]
        # Anchor on the longest PDF (by page count)
        anchor = max(members, key=lambda m: (m["pages"], 1 if m["orig_canonical"] else 0, m["path"]))
        a_sh, a_src = get_shingles(g["group"], anchor["path"])
        source_counts[a_src] += 1

        member_scores: dict[str, dict] = {}
        jaccs: list[float] = []
        conts: list[float] = []

        for m in members:
            if m["path"] == anchor["path"]:
                member_scores[m["path"]] = {
                    "jaccard": 1.0,
                    "containment": 1.0,
                    "label": "anchor",
                    "pages": m["pages"],
                    "text_source": a_src,
                }
                continue
            m_sh, m_src = get_shingles(g["group"], m["path"])
            source_counts[m_src] += 1
            if not a_sh or not m_sh:
                member_scores[m["path"]] = {
                    "jaccard": None,
                    "containment": None,
                    "label": "unscored",
                    "pages": m["pages"],
                    "text_source": m_src,
                }
                continue
            inter = len(a_sh & m_sh)
            union = len(a_sh | m_sh)
            jacc = round(inter / max(union, 1), 3)
            cont = round(inter / max(min(len(a_sh), len(m_sh)), 1), 3)
            jaccs.append(jacc)
            conts.append(cont)
            member_scores[m["path"]] = {
                "jaccard": jacc,
                "containment": cont,
                "label": classify(jacc, cont),
                "pages": m["pages"],
                "text_source": m_src,
            }

        if jaccs:
            max_j, max_c = max(jaccs), max(conts)
            avg_j = round(sum(jaccs) / len(jaccs), 3)
            avg_c = round(sum(conts) / len(conts), 3)
            group_label = classify(max_j, max_c)
        else:
            max_j = max_c = avg_j = avg_c = None
            group_label = "unscored"

        summary_counts[group_label] += 1
        out_groups[key] = {
            "label": group_label,
            "anchor_path": anchor["path"],
            "anchor_pages": anchor["pages"],
            "max_jaccard": max_j,
            "avg_jaccard": avg_j,
            "max_containment": max_c,
            "avg_containment": avg_c,
            "members": member_scores,
        }

    payload = {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "input_tables_only_groups": len(groups),
        "summary": dict(summary_counts),
        "text_sources": dict(source_counts),
        "groups": out_groups,
    }
    OUT_FILE.parent.mkdir(exist_ok=True)
    OUT_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in payload.items() if k != "groups"}, indent=2))


if __name__ == "__main__":
    main()
