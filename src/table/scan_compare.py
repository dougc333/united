#!/usr/bin/env python3
"""Scan corpus PDFs for PyMuPDF tables or compare PyMuPDF vs Docling extractions.

Subcommands:
    bin/py src/table/scan_compare.py scan [--workers 8] [--strategy lines] [--limit N] [--force] [--summary-only]
    bin/py src/table/scan_compare.py compare
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import statistics as st
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
SCAN_OUT = ROOT / "pymupdf-table-scan"
EXT_OUT = ROOT / "table-extraction"
SCHEMA = "pymupdf-table-scan/1"
SPACE = re.compile(r"\s+")
CLOSE = 0.9


# ---------------------------------------------------------------- PyMuPDF table scan
@dataclass(frozen=True)
class DocumentTask:
    key: str
    group: str
    document_id: str
    source: str
    pdf_path: str


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _norm_header(values: Iterable[Any]) -> list[str]:
    return [SPACE.sub(" ", str(v or "")).strip().casefold() for v in values]


def _header_sim(left: list[str], right: list[str]) -> float:
    if not any(left) or not any(right):
        return 0.0
    return SequenceMatcher(None, " | ".join(left), " | ".join(right), autojunk=False).ratio()


def _table_record(table: Any, page_number: int, w: float, h: float, idx: int) -> dict[str, Any]:
    bbox = [round(float(v), 3) for v in table.bbox]
    w, h = w or 1.0, h or 1.0
    return {
        "page": page_number, "table_index": idx, "row_count": int(table.row_count), "column_count": int(table.col_count),
        "nonempty_cells": sum(c is not None for row in table.rows for c in row.cells),
        "bbox": bbox, "bbox_normalized": [round(bbox[0] / w, 5), round(bbox[1] / h, 5), round(bbox[2] / w, 5), round(bbox[3] / h, 5)],
        "header": [str(v or "") for v in table.header.names], "header_external": bool(table.header.external),
    }


def _compatible(left: dict[str, Any], right: dict[str, Any]) -> tuple[bool, float]:
    if left["column_count"] != right["column_count"]:
        return False, 0.0
    lx0, _, lx1, _ = left["bbox_normalized"]
    rx0, _, rx1, _ = right["bbox_normalized"]
    delta = max(abs(lx0 - rx0), abs(lx1 - rx1))
    lh, rh = _norm_header(left["header"]), _norm_header(right["header"])
    sim = _header_sim(lh, rh)
    if sim >= 0.80 and delta <= 0.08:
        return True, sim + (0.08 - delta)
    if not (any(lh) and any(rh)) and delta <= 0.02:
        return True, 0.50 + (0.02 - delta)
    return False, 0.0


def _build_chains(tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for t in tables:
        by_page[t["page"]].append(t)
    chains: list[list[dict[str, Any]]] = []
    active: list[int] = []
    prev_page: int | None = None
    for pno in sorted(by_page):
        cur = sorted(by_page[pno], key=lambda t: t["bbox"][1])
        if prev_page is None or pno != prev_page + 1:
            active = []
        avail, next_active = set(active), []
        for tab in cur:
            matches = [(sc, ci) for ci in avail if (ok := _compatible(chains[ci][-1], tab))[0] and (sc := ok[1]) >= 0]
            if matches:
                _, ci = max(matches)
                chains[ci].append(tab)
                avail.remove(ci)
            else:
                chains.append([tab])
                ci = len(chains) - 1
            next_active.append(ci)
        active, prev_page = next_active, pno
    out = []
    for ci, ch in enumerate(chains):
        raw = sum(t["row_count"] for t in ch)
        rep = sum(not t["header_external"] for t in ch[1:])
        out.append({
            "chain_index": ci, "start_page": ch[0]["page"], "end_page": ch[-1]["page"], "page_count": len(ch),
            "raw_row_count": raw, "estimated_data_rows": max(0, raw - rep), "column_count": ch[0]["column_count"],
            "header": ch[0]["header"], "members": [{"page": t["page"], "table_index": t["table_index"], "row_count": t["row_count"]} for t in ch],
        })
    return out


def _scan_doc(task: DocumentTask, strategy: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    rec: dict[str, Any] = {
        "schema": SCHEMA, "scanned_at": _now_iso(), "key": task.key, "group": task.group,
        "document_id": task.document_id, "source": task.source, "status": "completed", "strategy": strategy,
        "page_count": 0, "pages_with_tables": 0, "table_count": 0, "tables": [], "chains": [], "page_errors": [],
    }
    try:
        with pymupdf.open(task.pdf_path) as doc:
            rec["page_count"] = len(doc)
            for i, page in enumerate(doc):
                try:
                    found = [_table_record(t, i + 1, page.rect.width, page.rect.height, j)
                             for j, t in enumerate(page.find_tables(strategy=strategy).tables)]
                    if found:
                        rec["pages_with_tables"] += 1
                        rec["tables"].extend(found)
                except Exception as exc:
                    rec["page_errors"].append({"page": i + 1, "error": f"{type(exc).__name__}: {exc}"})
        rec["table_count"] = len(rec["tables"])
        rec["chains"] = _build_chains(rec["tables"])
    except Exception as exc:
        rec["status"] = "failed"
        rec["error"] = f"{type(exc).__name__}: {exc}"
    rec["elapsed_seconds"] = round(time.perf_counter() - t0, 3)
    return rec


def _compact_ranges(nums: Iterable[int]) -> str:
    s = sorted(set(nums))
    if not s:
        return ""
    out, a, b = [], s[0], s[0]
    for n in s[1:]:
        if n == b + 1:
            b = n
        else:
            out.append(str(a) if a == b else f"{a}-{b}")
            a = b = n
    out.append(str(a) if a == b else f"{a}-{b}")
    return ", ".join(out)


def _summarize_scan(records: dict[str, dict[str, Any]], total_tasks: int, out_dir: Path) -> dict[str, Any]:
    done = [r for r in records.values() if r.get("status") == "completed"]
    failed = [r for r in records.values() if r.get("status") == "failed"]
    inv = []
    for d in done:
        if not d["tables"]:
            continue
        tpages = sorted({t["page"] for t in d["tables"]})
        mp = [c for c in d["chains"] if c["page_count"] > 1]
        longest = max(mp, key=lambda c: (c["estimated_data_rows"], c["page_count"]), default=None)
        inv.append({
            "group": d["group"], "document_id": d["document_id"], "source": d["source"],
            "document_pages": d["page_count"], "pages_with_tables": len(tpages), "table_pages": tpages,
            "table_page_ranges": _compact_ranges(tpages), "table_count": d["table_count"],
            "max_page_table_rows": max(t["row_count"] for t in d["tables"]),
            "max_page_table_columns": max(t["column_count"] for t in d["tables"]),
            "multi_page_chains": len(mp), "longest_chain_pages": longest["page_count"] if longest else 0,
            "longest_chain_estimated_rows": longest["estimated_data_rows"] if longest else 0,
        })
    inv.sort(key=lambda x: (int(x["group"].split("-", 2)[1]), x["document_id"].casefold()))
    summary = {
        "schema": SCHEMA, "generated_at": _now_iso(),
        "status": "complete" if len(done) + len(failed) >= total_tasks else "in-progress",
        "documents_discovered": total_tasks, "documents_completed": len(done), "documents_failed": len(failed),
        "pages_scanned": sum(r["page_count"] for r in done), "pages_with_tables": sum(r["pages_with_tables"] for r in done),
        "tables_detected": sum(r["table_count"] for r in done), "pdfs_with_tables": len(inv),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out_dir / "pdfs-with-tables.json").write_text(json.dumps(inv, indent=2, ensure_ascii=False) + "\n")
    return summary


def cmd_scan(args: argparse.Namespace) -> int:
    out_dir = args.output.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "documents.jsonl"
    tasks: list[DocumentTask] = []
    for g in sorted((p for p in ROOT.glob("group-*") if (p / "qc-result.json").exists()), key=lambda p: int(p.name.split("-", 2)[1])):
        for d in json.loads((g / "qc-result.json").read_text()).get("documents", []):
            did, src = str(d.get("document_id") or ""), str(d.get("source") or "")
            tasks.append(DocumentTask(f"{g.name}/{did}", g.name, did, src, str(ROOT / src)))
    records: dict[str, dict[str, Any]] = {}
    if log_path.exists():
        for line in log_path.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                if rec.get("key"):
                    records[rec["key"]] = rec
    if args.summary_only:
        print(json.dumps(_summarize_scan(records, len(tasks), out_dir), indent=2))
        return 0
    pending = [t for t in tasks if args.force or records.get(t.key, {}).get("status") != "completed"][:args.limit]
    print(f"discovered {len(tasks):,}; logged {len(records):,}; scanning {len(pending):,} with {args.workers} workers")
    t0 = time.perf_counter()
    with log_path.open("a", buffering=1) as log_fh, ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(_scan_doc, t, args.strategy): t for t in pending}
        for n, fut in enumerate(as_completed(futs), 1):
            rec = fut.result()
            log_fh.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
            records[rec["key"]] = rec
            rate = n / max(time.perf_counter() - t0, 1e-6)
            print(f"[{n:,}/{len(pending):,}] {rec['key']} {rec['status']} tables={rec['table_count']} rate={rate:.2f}/s", flush=True)
            if n % 25 == 0:
                _summarize_scan(records, len(tasks), out_dir)
    s = _summarize_scan(records, len(tasks), out_dir)
    print(f"done: {s['documents_completed']}/{s['documents_discovered']} docs, {s['tables_detected']} tables")
    return 0


# ---------------------------------------------------------------- engine comparison
def _load_engine_tables(folder: Path, meta: dict) -> list[dict]:
    out = []
    for t in meta["tables"]:
        with (folder / f"{t['file']}.csv").open(newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
        cells = Counter(SPACE.sub(" ", c).strip().lower() for r in rows for c in r)
        cells.pop("", None)
        out.append({"file": t["file"], "page": t["page"], "rows": t["rows"], "cols": t["cols"], "cells": cells})
    return out


def _cell_sim(a: Counter, b: Counter) -> float:
    denom = max(sum(a.values()), sum(b.values()))
    return sum((a & b).values()) / denom if denom else 1.0


def _pair_page(pm: list[dict], dl: list[dict]):
    cands = sorted(((_cell_sim(p["cells"], d["cells"]), i, j) for i, p in enumerate(pm) for j, d in enumerate(dl)), reverse=True)
    up, ud, pairs = set(), set(), []
    for s, i, j in cands:
        if i in up or j in ud or s == 0:
            continue
        up.add(i); ud.add(j)
        pairs.append((pm[i], dl[j], s))
    return pairs, [p for i, p in enumerate(pm) if i not in up], [d for j, d in enumerate(dl) if j not in ud]


def cmd_compare() -> int:
    rows_out, per_group, sims_by_group = [], defaultdict(Counter), defaultdict(list)
    docs, skipped = 0, Counter()
    for pm_meta_path in sorted((EXT_OUT / "pymupdf").glob("*/*/tables.json")):
        group, doc = pm_meta_path.parent.parent.name, pm_meta_path.parent.name
        dl_dir = EXT_OUT / "docling" / group / doc
        if not (dl_dir / "tables.json").exists():
            skipped["docling_unfinished"] += 1
            continue
        pm_meta, dl_meta = json.loads(pm_meta_path.read_text()), json.loads((dl_dir / "tables.json").read_text())
        if dl_meta.get("errors"):
            skipped["docling_error"] += 1
            continue
        docs += 1
        pm, dl = _load_engine_tables(pm_meta_path.parent, pm_meta), _load_engine_tables(dl_dir, dl_meta)
        by_page: dict[int, tuple[list, list]] = defaultdict(lambda: ([], []))
        for t in pm:
            by_page[t["page"]][0].append(t)
        for t in dl:
            by_page[t["page"]][1].append(t)
        g = per_group[group]
        g["pdfs"] += 1; g["pymupdf_tables"] += len(pm); g["docling_tables"] += len(dl)
        for page, (plist, dlist) in sorted(by_page.items()):
            pairs, op, od = _pair_page(plist, dlist)
            for p, d, s in pairs:
                same_shape = (p["rows"], p["cols"]) == (d["rows"], d["cols"])
                g["pairs"] += 1; g["close"] += s >= CLOSE; g["same_shape"] += same_shape
                sims_by_group[group].append(s)
                rows_out.append([group, doc, page, p["file"], d["file"], round(s, 3), f"{p['rows']}x{p['cols']}", f"{d['rows']}x{d['cols']}", same_shape])
            g["only_pymupdf"] += len(op); g["only_docling"] += len(od)

    with (EXT_OUT / "comparison.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["group", "pdf", "page", "pymupdf_table", "docling_table", "similarity", "pymupdf_shape", "docling_shape", "same_shape"])
        w.writerows(rows_out)

    tot = sum(per_group.values(), Counter())
    allsim = [r[5] for r in rows_out]
    lines = [
        "# PyMuPDF vs Docling table extraction", "",
        f"Compared {docs} PDFs (skipped: {dict(skipped) or 'none'}). Median pair similarity: {st.median(allsim):.2f}." if allsim else f"Compared {docs} PDFs.", "",
        f"- PyMuPDF: **{tot['pymupdf_tables']}**, Docling: **{tot['docling_tables']}**, Paired: **{tot['pairs']}** ({tot['close']} close, {tot['same_shape']} same shape).",
        f"- Only PyMuPDF: **{tot['only_pymupdf']}**, Only Docling: **{tot['only_docling']}**.", "",
        "| Group | PDFs | PyMuPDF | Docling | Paired | Close | Median sim | Only PyMuPDF | Only Docling |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for grp, g in sorted(per_group.items()):
        med = f"{st.median(sims_by_group[grp]):.2f}" if sims_by_group[grp] else "-"
        lines.append(f"| {grp} | {g['pdfs']} | {g['pymupdf_tables']} | {g['docling_tables']} | {g['pairs']} | {g['close']} | {med} | {g['only_pymupdf']} | {g['only_docling']} |")
    (EXT_OUT / "comparison.md").write_text("\n".join(lines) + "\n")
    print(f"{docs} PDFs compared, {tot['pairs']} pairs ({tot['close']} close) -> comparison.md & comparison.csv")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("scan")
    ps.add_argument("--output", type=Path, default=SCAN_OUT)
    ps.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    ps.add_argument("--strategy", choices=("lines", "lines_strict", "text"), default="lines")
    ps.add_argument("--limit", type=int)
    ps.add_argument("--force", action="store_true")
    ps.add_argument("--summary-only", action="store_true")
    sub.add_parser("compare")
    a = ap.parse_args()
    return cmd_scan(a) if a.cmd == "scan" else cmd_compare()


if __name__ == "__main__":
    raise SystemExit(main())
