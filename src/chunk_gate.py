#!/usr/bin/env python3
"""Automated Python table-detection audit & chunking quality gate.

Reads extracted tables (CSV + Markdown + layout.json + merged/merged.json + manual/manual.json)
from table-extraction/pymupdf/, runs:
  1. Automated Python table-quality detection (flags empty, 1-row/1-col, low-density, TOC-like, unanchored tables)
  2. Document-level dedup (canonical PDFs from duplicate-groups.csv) + table-level MD5 dedup
  3. Context-anchored row-group chunking (repeats section heading + column header on splits; attaches footnotes)
  4. Quality gate report (dedup/chunk-gate-report.json) + accepted chunks (dedup/chunks-ready.jsonl)
     + quarantined fragments (dedup/chunk-gate-quarantine.jsonl)

Usage:
    python3 src/chunk_gate.py --groups 01-12
    python3 src/chunk_gate.py --all
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "table-extraction" / "pymupdf"
DEDUP = ROOT / "dedup"
DUP_CSV = ROOT / "duplicate-groups.csv"
LAYOUTS_JSON = ROOT / "pdf-layouts.json"

BOILERPLATE_CELL = re.compile(r"^(\s*|[-–—]+|n/?a|none|null)$", re.I)
TOC_DOTS = re.compile(r"\.{4,}|\s+\d{1,3}\s*$")
GENERIC_COL = re.compile(r"^(col\s*\d+|column\s*\d+|unnamed.*|\d+)$", re.I)
CMS_RE = re.compile(r"\b([HSRE]\d{4})[-_](\d{3})(?:[-_](\d{3}))?\b", re.I)
YEAR_RE = re.compile(r"\b(202[0-9])\b")
STATE_RE = re.compile(
    r"(?:^|[-_/])(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC|PR)(?:[-_/]|$)"
)


def extract_routing_meta(source_path: str) -> dict:
    """Extract optional routing metadata (None when absent) plus scope ('plan' | 'state' | 'general')."""
    pl = source_path.lower()
    m_cms = CMS_RE.search(source_path)
    plan_id = f"{m_cms.group(1).upper()}-{m_cms.group(2)}" if m_cms else None
    m_st = STATE_RE.search(source_path)
    state = m_st.group(1) if m_st else None
    m_yr = YEAR_RE.search(source_path)
    year = m_yr.group(1) if m_yr else None
    if any(k in pl for k in ("dsnp", "d-snp", "dual-complete", "dualcomplete", "eg-h")):
        program = "D-SNP"
    elif any(k in pl for k in ("medicaid", "community-plan", "communityplan", "chip", "kancare", "tenncare")):
        program = "Medicaid"
    elif "safetrip" in pl:
        program = "SafeTrip"
    elif any(k in pl for k in ("medicare", "mapd", "eoc", "anoc", "part-d", "pdp")) or plan_id:
        program = "Medicare"
    else:
        program = None
    scope = "plan" if plan_id else ("state" if state else "general")
    return {"program": program, "state": state, "plan_id": plan_id, "year": year, "scope": scope}


def load_duplicate_clusters() -> tuple[set[str], dict[str, dict]]:
    """For each duplicate group in duplicate-groups.csv, keep the LONGEST PDF (by page count)
    for indexing/chunking and mark the rest as skipped, while returning cluster browse metadata
    keyed by the winning longest PDF's relative path."""
    drop: set[str] = set()
    by_winner: dict[str, dict] = {}
    if not DUP_CSV.exists():
        return drop, by_winner

    page_counts: dict[str, int] = {}
    if LAYOUTS_JSON.exists():
        for r in json.loads(LAYOUTS_JSON.read_text(encoding="utf-8")):
            if r.get("path"):
                page_counts[r["path"]] = int(r.get("pages") or 0)

    clusters: dict[tuple[str, str], dict] = {}
    with DUP_CSV.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            p = (r.get("path") or "").strip()
            if not p:
                continue
            key = (r["group"].strip(), r["dup_id"].strip())
            c = clusters.setdefault(key, {"group": key[0], "dup_id": key[1], "signals": r.get("signals", ""), "members": []})
            c["members"].append({"path": p, "pages": page_counts.get(p, 0), "orig_canonical": r.get("is_canonical") == "True"})

    for c in clusters.values():
        members = c["members"]
        # Pick longest page-count PDF (tie-break: original canonical flag, then deterministic path)
        winner = max(members, key=lambda m: (m["pages"], 1 if m["orig_canonical"] else 0, m["path"]))
        wpath = winner["path"]
        for m in members:
            if m["path"] != wpath:
                drop.add(m["path"])
        by_winner[wpath] = {
            "key": f"exact/{c['group']}/{c['dup_id']}",
            "group": c["group"],
            "dup_id": c["dup_id"],
            "signals": c["signals"],
            "canonical_path": wpath,
            "canonical_pages": winner["pages"],
            "members": [{"path": m["path"], "pages": m["pages"]} for m in sorted(members, key=lambda x: (-x["pages"], x["path"]))],
        }
    return drop, by_winner


def norm_cell(s: object) -> str:
    if isinstance(s, list):
        s = " ".join(norm_cell(x) for x in s if x)
    elif isinstance(s, dict):
        s = s.get("text") or " ".join(str(v) for v in s.values() if isinstance(v, str))
    return re.sub(r"\s+", " ", str(s or "")).strip()


def read_csv_rows(path: Path) -> list[list[str]]:
    if not path.is_file():
        return []
    try:
        with path.open(encoding="utf-8", newline="") as f:
            rows = [[norm_cell(c) for c in r] for r in csv.reader(f)]
    except OSError:
        return []
    return [r for r in rows if any(r)]


def table_hash(rows: list[list[str]]) -> str:
    norm = [[c.lower() for c in r] for r in rows]
    return hashlib.md5(json.dumps(norm, ensure_ascii=False).encode("utf-8")).hexdigest()


def logical_tables(pdf_dir: Path) -> list[dict]:
    """Resolve logical tables in precedence order: manual/x* -> merged/m* -> unmerged p*."""
    tj = pdf_dir / "tables.json"
    if not tj.is_file():
        return []
    meta = json.loads(tj.read_text(encoding="utf-8"))
    source = meta.get("source", "")
    lj = pdf_dir / "layout.json"
    lay = json.loads(lj.read_text(encoding="utf-8")).get("tables", {}) if lj.is_file() else {}
    mj = pdf_dir / "merged" / "merged.json"
    merged = json.loads(mj.read_text(encoding="utf-8")).get("merged", []) if mj.is_file() else []
    chain_of = {m["members"][0]: m for m in merged if m.get("members")}
    hidden = {f for m in merged for f in (m.get("members") or [])}

    out: list[dict] = []
    for t in meta.get("tables") or []:
        f = t["file"]
        l0 = lay.get(f, {})
        if f in chain_of:
            m = chain_of[f]
            last_l = lay.get(m["members"][-1], {})
            out.append({
                "file": m["file"],
                "kind": "merged",
                "source": source,
                "pages": m["pages"],
                "csv_path": pdf_dir / "merged" / f"{m['file']}.csv",
                "md_path": pdf_dir / "merged" / f"{m['file']}.md",
                "context_above": norm_cell(l0.get("context_above", "")),
                "footnote": norm_cell(last_l.get("footnote", "")),
            })
        elif f not in hidden:
            out.append({
                "file": f,
                "kind": "page",
                "source": source,
                "pages": [t["page"], t["page"]],
                "csv_path": pdf_dir / f"{f}.csv",
                "md_path": pdf_dir / f"{f}.md",
                "context_above": norm_cell(l0.get("context_above", "")),
                "footnote": norm_cell(l0.get("footnote", "")),
            })

    mp = pdf_dir / "manual" / "manual.json"
    for m in (json.loads(mp.read_text(encoding="utf-8")).get("manual", []) if mp.is_file() else []):
        out.append({
            "file": m["file"],
            "kind": "manual",
            "source": source,
            "pages": m["pages"],
            "csv_path": pdf_dir / "manual" / f"{m['file']}.csv",
            "md_path": pdf_dir / "manual" / f"{m['file']}.md",
            "context_above": "",
            "footnote": "",
        })
    return out


def audit_table_rows(rows: list[list[str]], context_above: str) -> tuple[str | None, dict]:
    """Step 1 automated Python table-quality detector. Returns (reject_reason_or_None, stats)."""
    if not rows:
        return "empty_table", {"rows": 0, "cols": 0, "chars": 0, "empty_ratio": 1.0}
    n_rows = len(rows)
    n_cols = max((len(r) for r in rows), default=0)
    non_empty_cols = sum(1 for c in range(n_cols) if any(c < len(r) and not BOILERPLATE_CELL.match(r[c]) for r in rows))
    total_cells = max(n_rows * max(n_cols, 1), 1)
    empty_cells = sum(1 for r in rows for c in r if BOILERPLATE_CELL.match(c)) + sum(max(0, n_cols - len(r)) for r in rows)
    empty_ratio = empty_cells / total_cells
    all_text = " ".join(c for r in rows for c in r if c)
    chars = len(re.sub(r"\s+", "", all_text))

    stats = {
        "rows": n_rows,
        "cols": non_empty_cols,
        "chars": chars,
        "empty_ratio": round(empty_ratio, 3),
    }

    if n_rows < 2 or non_empty_cols < 2:
        return "too_small_grid", stats
    if chars < 40:
        return "too_small_text", stats
    if empty_ratio > 0.65:
        return "low_density", stats

    # TOC-like check: majority of rows have dot-leaders or trailing page-number-only right column
    toc_hits = sum(1 for r in rows if any(TOC_DOTS.search(c) for c in r) and re.fullmatch(r"\d{1,3}", r[-1] if r else ""))
    if n_rows >= 3 and toc_hits / n_rows >= 0.6:
        return "toc_like", stats

    # Context anchor check: require either context_above OR meaningful header row
    header = [c for c in rows[0] if c]
    meaningful_header = any(len(c) >= 3 and not GENERIC_COL.match(c) and not re.fullmatch(r"[\d$%.,\-/]+", c) for c in header)
    stats["has_context_above"] = bool(context_above)
    stats["has_meaningful_header"] = meaningful_header
    if not context_above and not meaningful_header:
        return "no_context_anchor", stats

    return None, stats


def rows_to_md(header: list[str], body: list[list[str]]) -> str:
    width = max(len(header), max((len(r) for r in body), default=0))
    pad = lambda r: [c.replace("|", "\\|") for r in [r] for c in (r + [""] * (width - len(r)))]
    h = pad(header)
    lines = ["| " + " | ".join(h) + " |", "| " + " | ".join(["---"] * width) + " |"]
    for r in body:
        lines.append("| " + " | ".join(pad(r)) + " |")
    return "\n".join(lines)


def parse_group_arg(spec: str) -> set[str]:
    out: set[str] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            for n in range(int(a), int(b) + 1):
                out.add(f"group-{n:02d}")
        else:
            out.add(f"group-{int(part):02d}")
    return out


def run_gate(group_prefixes: set[str] | None, max_rows_per_chunk: int) -> dict:
    non_canonical, winner_clusters = load_duplicate_clusters()
    seen_hashes: dict[str, dict] = {}
    accepted_chunks: list[dict] = []
    quarantine: list[dict] = []
    reasons: Counter[str] = Counter()
    group_stats: dict[str, dict] = {}

    if not EXT.exists():
        raise SystemExit(f"Missing extraction dir: {EXT}")

    for gdir in sorted(EXT.glob("group-*")):
        if not gdir.is_dir():
            continue
        if group_prefixes and gdir.name[:8] not in group_prefixes:
            continue
        gs = {
            "pdfs_scanned": 0,
            "pdfs_skipped_dup": 0,
            "logical_tables": 0,
            "table_dups_collapsed": 0,
            "quarantined": 0,
            "chunks_accepted": 0,
            "chunks_with_heading": 0,
        }
        for pdf_dir in sorted(p for p in gdir.iterdir() if p.is_dir()):
            gs["pdfs_scanned"] += 1
            ltabs = logical_tables(pdf_dir)
            src_path = ltabs[0]["source"] if ltabs else ""
            if src_path and src_path in non_canonical:
                gs["pdfs_skipped_dup"] += 1
                reasons["dup_pdf_shorter_in_cluster"] += len(ltabs)
                continue
            dup_cluster = winner_clusters.get(src_path)
            routing_meta = extract_routing_meta(src_path)

            for t in ltabs:
                gs["logical_tables"] += 1
                rows = read_csv_rows(t["csv_path"])
                reason, stats = audit_table_rows(rows, t["context_above"])
                if reason:
                    gs["quarantined"] += 1
                    reasons[reason] += 1
                    quarantine.append({
                        "group": gdir.name,
                        "pdf": pdf_dir.name,
                        "source": t["source"],
                        "file": t["file"],
                        "pages": t["pages"],
                        "reason": reason,
                        "stats": stats,
                    })
                    continue

                th = table_hash(rows)
                if th in seen_hashes:
                    gs["table_dups_collapsed"] += 1
                    reasons["dup_table_exact"] += 1
                    seen_hashes[th]["also_in"].append(f"{gdir.name}/{pdf_dir.name}:{t['file']}")
                    continue

                # Build row-group chunks with repeated header + context anchor
                header, body = rows[0], rows[1:]
                first_chunk_rec = None
                n_splits = max(1, (len(body) + max_rows_per_chunk - 1) // max_rows_per_chunk)
                for idx in range(n_splits):
                    part_rows = body[idx * max_rows_per_chunk : (idx + 1) * max_rows_per_chunk]
                    if not part_rows:
                        continue
                    p0, p1 = t["pages"][0], t["pages"][-1]
                    page_str = f"p.{p0}" if p0 == p1 else f"pp.{p0}-{p1}"
                    ctx_lines = [f"Document: {pdf_dir.name} ({gdir.name}, {page_str})"]
                    if t["context_above"]:
                        ctx_lines.append(f"Section: {t['context_above']}")
                    if n_splits > 1:
                        ctx_lines.append(f"Part: {idx + 1}/{n_splits}")
                    md_body = rows_to_md(header, part_rows)
                    if idx == n_splits - 1 and t["footnote"]:
                        md_body += f"\n\nFootnote: {t['footnote']}"
                    text = "\n".join(ctx_lines) + "\n\n" + md_body
                    est_tokens = max(1, len(text) // 4)
                    rec = {
                        "chunk_id": f"{gdir.name}/{pdf_dir.name}/{t['file']}#part{idx + 1}",
                        "group": gdir.name,
                        "pdf": pdf_dir.name,
                        "source": t["source"],
                        **routing_meta,
                        "file": t["file"],
                        "kind": t["kind"],
                        "pages": t["pages"],
                        "table_hash": th,
                        "context_above": t["context_above"],
                        "has_footnote": bool(t["footnote"]),
                        "est_tokens": est_tokens,
                        "also_in": [],
                        "dup_cluster": dup_cluster,
                        "text": text,
                    }
                    if first_chunk_rec is None:
                        first_chunk_rec = rec
                    accepted_chunks.append(rec)
                    gs["chunks_accepted"] += 1
                    if t["context_above"]:
                        gs["chunks_with_heading"] += 1

                if first_chunk_rec is not None:
                    seen_hashes[th] = first_chunk_rec

        group_stats[gdir.name] = gs

    tokens = [c["est_tokens"] for c in accepted_chunks]
    p50 = int(statistics.median(tokens)) if tokens else 0
    p95 = int(sorted(tokens)[int(len(tokens) * 0.95)]) if tokens else 0
    report = {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "groups_evaluated": len(group_stats),
        "total_pdfs_scanned": sum(g["pdfs_scanned"] for g in group_stats.values()),
        "total_pdfs_skipped_dup": sum(g["pdfs_skipped_dup"] for g in group_stats.values()),
        "total_logical_tables": sum(g["logical_tables"] for g in group_stats.values()),
        "total_table_dups_collapsed": sum(g["table_dups_collapsed"] for g in group_stats.values()),
        "total_quarantined": len(quarantine),
        "total_chunks_accepted": len(accepted_chunks),
        "est_tokens_p50": p50,
        "est_tokens_p95": p95,
        "drop_reasons": dict(reasons.most_common()),
        "by_group": group_stats,
    }

    DEDUP.mkdir(exist_ok=True)
    (DEDUP / "chunk-gate-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with (DEDUP / "chunks-ready.jsonl").open("w", encoding="utf-8") as f:
        for c in accepted_chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    with (DEDUP / "chunk-gate-quarantine.jsonl").open("w", encoding="utf-8") as f:
        for q in quarantine:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--groups", default="01-12", help="Group numbers or ranges, e.g. '01-12' or '01,05,10-12'")
    ap.add_argument("--all", action="store_true", help="Run across all extracted groups")
    ap.add_argument("--max-rows", type=int, default=25, help="Max data rows per chunk (default: 25)")
    a = ap.parse_args()
    prefixes = None if a.all else parse_group_arg(a.groups)
    rep = run_gate(prefixes, a.max_rows)
    print(json.dumps({k: v for k, v in rep.items() if k != "by_group"}, indent=2))


if __name__ == "__main__":
    main()
