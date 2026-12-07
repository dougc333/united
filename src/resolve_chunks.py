#!/usr/bin/env python3
"""Near-duplicate table chunk resolver (post-processing over dedup/chunks-ready.jsonl).

Leaves dedup/chunks-ready.jsonl untouched for before/after comparison and writes:
  - dedup/chunks-resolved.jsonl
  - dedup/chunks-resolved-report.json

Uses an inverted index on normalized table rows to find near-duplicate table chunks
(Jaccard >= 0.75 or containment >= 0.85), clusters them via union-find, selects the
richest canonical chunk (section heading + column header + most rows), appends any
unique missing data rows from cluster members, and unions all source PDFs into one
single canonical chunk.

Usage:
    python3 src/resolve_chunks.py
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEDUP = ROOT / "dedup"
IN_FILE = DEDUP / "chunks-ready.jsonl"
OUT_CHUNKS = DEDUP / "chunks-resolved.jsonl"
OUT_REPORT = DEDUP / "chunks-resolved-report.json"

MD_SEP = re.compile(r"^\|\s*---")


def parse_chunk_table(text: str) -> tuple[list[str], list[list[str]], str]:
    """Extract (prefix_lines, md_rows, footnote) from a chunks-ready.jsonl text payload."""
    prefix: list[str] = []
    md_rows: list[list[str]] = []
    footnote = ""
    in_table = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            in_table = True
            if MD_SEP.match(s):
                continue
            cells = [re.sub(r"\s+", " ", c.replace("\\|", "|")).strip() for c in s[1:-1].split("|")]
            md_rows.append(cells)
        elif not in_table:
            if s:
                prefix.append(s)
        elif s.startswith("Footnote:"):
            footnote = s[len("Footnote:") :].strip()
    return prefix, md_rows, footnote


def norm_row_key(row: list[str]) -> str:
    cells = [re.sub(r"\s+", " ", c).strip().lower() for c in row]
    return " | ".join(c for c in cells if c)


def rows_to_md(header: list[str], body: list[list[str]]) -> str:
    width = max(len(header), max((len(r) for r in body), default=0))
    pad = lambda r: [c.replace("|", "\\|") for c in (r + [""] * (width - len(r)))]
    lines = ["| " + " | ".join(pad(header)) + " |", "| " + " | ".join(["---"] * width) + " |"]
    for r in body:
        lines.append("| " + " | ".join(pad(r)) + " |")
    return "\n".join(lines)


def resolve(in_path: Path, jaccard_min: float = 0.75, contain_min: float = 0.85) -> dict:
    if not in_path.is_file():
        raise SystemExit(f"Missing input file: {in_path}")

    chunks = [json.loads(line) for line in in_path.open(encoding="utf-8") if line.strip()]
    n = len(chunks)

    parsed: list[tuple[list[str], list[list[str]], str, set[str]]] = []
    row_to_idx: dict[str, list[int]] = defaultdict(list)

    for i, c in enumerate(chunks):
        prefix, rows, footnote = parse_chunk_table(c["text"])
        keys = {norm_row_key(r) for r in rows if norm_row_key(r)}
        parsed.append((prefix, rows, footnote, keys))
        for k in keys:
            row_to_idx[k].append(i)

    # Union-Find for near-duplicate clusters
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    pair_sims: dict[tuple[int, int], float] = {}
    for i in range(n):
        keys_i = parsed[i][3]
        if len(keys_i) < 3:
            continue
        overlap_counts: Counter[int] = Counter()
        for k in keys_i:
            # Skip ultra-common boilerplate rows shared by >150 tables
            postings = row_to_idx[k]
            if len(postings) > 150:
                continue
            for j in postings:
                if j > i:
                    overlap_counts[j] += 1
        for j, inter in overlap_counts.items():
            if inter < 2:
                continue
            keys_j = parsed[j][3]
            if len(keys_j) < 3:
                continue
            union_sz = len(keys_i | keys_j)
            min_sz = min(len(keys_i), len(keys_j))
            jacc = inter / max(union_sz, 1)
            contain = inter / max(min_sz, 1)
            if jacc >= jaccard_min or (contain >= contain_min and inter >= 3):
                union(i, j)
                pair_sims[(i, j)] = round(max(jacc, contain), 3)

    clusters: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        clusters[find(i)].append(i)

    resolved: list[dict] = []
    near_dup_clusters = 0
    near_dup_chunks_collapsed = 0
    top_merges: list[dict] = []

    for root_idx, members in sorted(clusters.items(), key=lambda kv: kv[1][0]):
        if len(members) == 1:
            c = chunks[members[0]]
            all_sources = [f"{c['group']}/{c['pdf']}:{c['file']}"] + list(c.get("also_in") or [])
            resolved.append({
                **c,
                "near_dup_merged": 0,
                "merged_from": [],
                "total_sources": len(all_sources),
                "sources": all_sources,
            })
            continue

        near_dup_clusters += 1
        near_dup_chunks_collapsed += len(members) - 1

        # Pick richest canonical chunk: has context_above, more rows, more sources, shorter/cleaner id
        def score(idx: int) -> tuple:
            c = chunks[idx]
            _, rows, fn, _ = parsed[idx]
            return (
                1 if c.get("context_above") else 0,
                1 if fn else 0,
                len(rows),
                len(c.get("also_in") or []),
                -idx,
            )

        best_idx = max(members, key=score)
        best = chunks[best_idx]
        best_prefix, best_rows, best_fn, best_keys = parsed[best_idx]

        # Merge any extra unique data rows from other cluster members (preserving order)
        merged_rows = list(best_rows)
        seen_keys = set(best_keys)
        extra_rows_added = 0
        for m_idx in members:
            if m_idx == best_idx:
                continue
            _, m_rows, m_fn, _ = parsed[m_idx]
            if not best_fn and m_fn:
                best_fn = m_fn
            for r in m_rows:
                rk = norm_row_key(r)
                if rk and rk not in seen_keys:
                    merged_rows.append(r)
                    seen_keys.add(rk)
                    extra_rows_added += 1

        # Rebuild text if extra rows or footnote were merged in
        if extra_rows_added > 0 or (best_fn and "Footnote:" not in best["text"]):
            md_body = rows_to_md(merged_rows[0], merged_rows[1:]) if len(merged_rows) >= 2 else best["text"]
            if best_fn:
                md_body += f"\n\nFootnote: {best_fn}"
            new_text = "\n".join(best_prefix) + "\n\n" + md_body
        else:
            new_text = best["text"]

        # Union all provenance sources (deduped, order-preserving)
        sources: list[str] = []
        seen_src: set[str] = set()
        merged_from: list[dict] = []
        for m_idx in [best_idx] + [x for x in members if x != best_idx]:
            mc = chunks[m_idx]
            primary = f"{mc['group']}/{mc['pdf']}:{mc['file']}"
            for s in [primary] + list(mc.get("also_in") or []):
                if s not in seen_src:
                    seen_src.add(s)
                    sources.append(s)
            if m_idx != best_idx:
                lo, hi = min(best_idx, m_idx), max(best_idx, m_idx)
                merged_from.append({
                    "chunk_id": mc["chunk_id"],
                    "source": primary,
                    "exact_copies": 1 + len(mc.get("also_in") or []),
                    "similarity": pair_sims.get((lo, hi), contain_min),
                })

        est_tokens = max(1, len(new_text) // 4)
        rec = {
            **best,
            "est_tokens": est_tokens,
            "text": new_text,
            "near_dup_merged": len(members) - 1,
            "extra_rows_added": extra_rows_added,
            "merged_from": merged_from,
            "total_sources": len(sources),
            "sources": sources,
        }
        resolved.append(rec)
        top_merges.append({
            "chunk_id": best["chunk_id"],
            "group": best["group"],
            "near_dup_merged": len(members) - 1,
            "extra_rows_added": extra_rows_added,
            "total_sources": len(sources),
        })

    tokens = [r["est_tokens"] for r in resolved]
    p50 = int(statistics.median(tokens)) if tokens else 0
    p95 = int(sorted(tokens)[int(len(tokens) * 0.95)]) if tokens else 0
    by_group: dict[str, dict] = {}
    for c in chunks:
        g = by_group.setdefault(c["group"], {"before_chunks": 0, "after_chunks": 0, "near_dups_collapsed": 0, "total_sources": 0})
        g["before_chunks"] += 1
    for r in resolved:
        g = by_group.setdefault(r["group"], {"before_chunks": 0, "after_chunks": 0, "near_dups_collapsed": 0, "total_sources": 0})
        g["after_chunks"] += 1
        g["near_dups_collapsed"] += r["near_dup_merged"]
        g["total_sources"] += r["total_sources"]

    report = {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "before_chunks": n,
        "after_chunks": len(resolved),
        "near_dup_clusters": near_dup_clusters,
        "near_dup_chunks_collapsed": near_dup_chunks_collapsed,
        "reduction_pct": round(100.0 * near_dup_chunks_collapsed / max(n, 1), 1),
        "total_sources_preserved": sum(r["total_sources"] for r in resolved),
        "est_tokens_p50": p50,
        "est_tokens_p95": p95,
        "jaccard_min": jaccard_min,
        "contain_min": contain_min,
        "top_merges": sorted(top_merges, key=lambda x: (-x["near_dup_merged"], -x["total_sources"]))[:25],
        "by_group": dict(sorted(by_group.items())),
    }

    OUT_REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    with OUT_CHUNKS.open("w", encoding="utf-8") as f:
        for r in resolved:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=IN_FILE)
    ap.add_argument("--jaccard", type=float, default=0.75)
    ap.add_argument("--contain", type=float, default=0.85)
    a = ap.parse_args()
    rep = resolve(a.input, a.jaccard, a.contain)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("by_group", "top_merges")}, indent=2))


if __name__ == "__main__":
    main()
