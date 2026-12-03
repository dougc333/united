#!/usr/bin/env python3
"""Resumably scan every PDF in the 30 groups with PyMuPDF tables.

Hierarchy:

    corpus -> group -> document -> page -> detected table -> continuation chain

PyMuPDF detects tables independently on each page.  This program preserves
those page-local results and also builds conservative cross-page chains when
adjacent tables have the same column count, compatible horizontal geometry,
and matching headers.

The append-only document log is the source of truth.  Re-running the command
skips successful document keys already present in the log and regenerates the
summary files.  No source PDF, harness, spec, or QC result is modified.

Examples::

    python src/table/scan_pymupdf_tables.py --workers 8
    python src/table/scan_pymupdf_tables.py --limit 5 --workers 2
    python src/table/scan_pymupdf_tables.py --summary-only
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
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
DEFAULT_OUTPUT = ROOT / "pymupdf-table-scan"
SCHEMA = "pymupdf-table-scan/1"
SPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class DocumentTask:
    key: str
    group: str
    document_id: str
    source: str
    pdf_path: str


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def normalize_header(values: Iterable[Any]) -> list[str]:
    return [SPACE.sub(" ", str(value or "")).strip().casefold() for value in values]


def header_similarity(left: list[str], right: list[str]) -> float:
    if not any(left) or not any(right):
        return 0.0
    return SequenceMatcher(None, " | ".join(left), " | ".join(right), autojunk=False).ratio()


def table_record(table: Any, page_number: int, page_width: float, page_height: float, table_index: int) -> dict[str, Any]:
    bbox = [round(float(value), 3) for value in table.bbox]
    width = page_width or 1.0
    height = page_height or 1.0
    header_names = [str(value or "") for value in table.header.names]
    nonempty_cells = sum(cell is not None for row in table.rows for cell in row.cells)
    return {
        "page": page_number,
        "table_index": table_index,
        "row_count": int(table.row_count),
        "column_count": int(table.col_count),
        "nonempty_cells": nonempty_cells,
        "bbox": bbox,
        "bbox_normalized": [round(bbox[0] / width, 5), round(bbox[1] / height, 5), round(bbox[2] / width, 5), round(bbox[3] / height, 5)],
        "header": header_names,
        "header_external": bool(table.header.external),
    }


def compatible(left: dict[str, Any], right: dict[str, Any]) -> tuple[bool, float]:
    """Return whether page-local tables are a conservative continuation pair."""
    if left["column_count"] != right["column_count"]:
        return False, 0.0
    lx0, _ly0, lx1, _ly1 = left["bbox_normalized"]
    rx0, _ry0, rx1, _ry1 = right["bbox_normalized"]
    edge_delta = max(abs(lx0 - rx0), abs(lx1 - rx1))
    similarity = header_similarity(normalize_header(left["header"]), normalize_header(right["header"]))
    headers_present = any(normalize_header(left["header"])) and any(normalize_header(right["header"]))
    if similarity >= 0.80 and edge_delta <= 0.08:
        return True, similarity + (0.08 - edge_delta)
    if not headers_present and edge_delta <= 0.02:
        return True, 0.50 + (0.02 - edge_delta)
    return False, 0.0


def build_chains(tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Greedily join compatible tables on immediately adjacent pages."""
    by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for table in tables:
        by_page[table["page"]].append(table)
    chains: list[list[dict[str, Any]]] = []
    active: list[int] = []
    previous_page: int | None = None
    for page_number in sorted(by_page):
        current = sorted(by_page[page_number], key=lambda table: table["bbox"][1])
        if previous_page is None or page_number != previous_page + 1:
            active = []
        available = set(active)
        next_active: list[int] = []
        for table in current:
            matches: list[tuple[float, int]] = []
            for chain_index in available:
                ok, score = compatible(chains[chain_index][-1], table)
                if ok:
                    matches.append((score, chain_index))
            if matches:
                _score, chain_index = max(matches)
                chains[chain_index].append(table)
                available.remove(chain_index)
            else:
                chains.append([table])
                chain_index = len(chains) - 1
            next_active.append(chain_index)
        active = next_active
        previous_page = page_number

    records: list[dict[str, Any]] = []
    for chain_index, chain in enumerate(chains):
        embedded_repeated_headers = sum(not table["header_external"] for table in chain[1:])
        raw_rows = sum(table["row_count"] for table in chain)
        records.append({
            "chain_index": chain_index,
            "start_page": chain[0]["page"],
            "end_page": chain[-1]["page"],
            "page_count": len(chain),
            "raw_row_count": raw_rows,
            "estimated_data_rows": max(0, raw_rows - embedded_repeated_headers),
            "column_count": chain[0]["column_count"],
            "header": chain[0]["header"],
            "members": [{"page": table["page"], "table_index": table["table_index"], "row_count": table["row_count"]} for table in chain],
        })
    return records


def scan_document(task: DocumentTask, strategy: str) -> dict[str, Any]:
    started = time.perf_counter()
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "scanned_at": now_iso(),
        "key": task.key,
        "group": task.group,
        "document_id": task.document_id,
        "source": task.source,
        "status": "completed",
        "strategy": strategy,
        "page_count": 0,
        "pages_with_tables": 0,
        "table_count": 0,
        "tables": [],
        "chains": [],
        "page_errors": [],
    }
    try:
        with pymupdf.open(task.pdf_path) as document:
            result["page_count"] = len(document)
            for page_index, page in enumerate(document):
                try:
                    finder = page.find_tables(strategy=strategy)
                    detected = [
                        table_record(table, page_index + 1, page.rect.width, page.rect.height, table_index)
                        for table_index, table in enumerate(finder.tables)
                    ]
                    if detected:
                        result["pages_with_tables"] += 1
                        result["tables"].extend(detected)
                except Exception as exc:  # keep the remaining pages scanable
                    result["page_errors"].append({"page": page_index + 1, "error": f"{type(exc).__name__}: {exc}"})
        result["table_count"] = len(result["tables"])
        result["chains"] = build_chains(result["tables"])
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = f"{type(exc).__name__}: {exc}"
    result["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    return result


def discover_tasks() -> list[DocumentTask]:
    groups = sorted(
        (path for path in ROOT.glob("group-*") if (path / "qc-result.json").exists()),
        key=lambda path: int(path.name.split("-", 2)[1]),
    )
    tasks: list[DocumentTask] = []
    for group in groups:
        qc = json.loads((group / "qc-result.json").read_text())
        for document in qc.get("documents", []):
            document_id = str(document.get("document_id") or "")
            source = str(document.get("source") or "")
            key = f"{group.name}/{document_id}"
            tasks.append(DocumentTask(key, group.name, document_id, source, str(ROOT / source)))
    return tasks


def load_log(path: Path) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return records
    for line_number, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            print(f"warning: ignoring malformed {path}:{line_number}: {exc}")
            continue
        if record.get("key"):
            records[record["key"]] = record
    return records


def compact_table(document: dict[str, Any], table: dict[str, Any]) -> dict[str, Any]:
    return {
        "group": document["group"],
        "document_id": document["document_id"],
        "source": document["source"],
        **table,
    }


def compact_ranges(values: Iterable[int]) -> str:
    numbers = sorted(set(values))
    if not numbers:
        return ""
    ranges: list[str] = []
    start = end = numbers[0]
    for number in numbers[1:]:
        if number == end + 1:
            end = number
        else:
            ranges.append(str(start) if start == end else f"{start}-{end}")
            start = end = number
    ranges.append(str(start) if start == end else f"{start}-{end}")
    return ", ".join(ranges)


def document_inventory(completed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    inventory: list[dict[str, Any]] = []
    for document in completed:
        if not document["tables"]:
            continue
        table_pages = sorted({table["page"] for table in document["tables"]})
        multi_page = [chain for chain in document["chains"] if chain["page_count"] > 1]
        longest = max(multi_page, key=lambda chain: (chain["estimated_data_rows"], chain["page_count"]), default=None)
        inventory.append({
            "group": document["group"],
            "document_id": document["document_id"],
            "source": document["source"],
            "document_pages": document["page_count"],
            "pages_with_tables": len(table_pages),
            "table_pages": table_pages,
            "table_page_ranges": compact_ranges(table_pages),
            "table_count": document["table_count"],
            "max_page_table_rows": max(table["row_count"] for table in document["tables"]),
            "max_page_table_columns": max(table["column_count"] for table in document["tables"]),
            "multi_page_chains": len(multi_page),
            "longest_chain_pages": longest["page_count"] if longest else 0,
            "longest_chain_estimated_rows": longest["estimated_data_rows"] if longest else 0,
        })
    return sorted(inventory, key=lambda item: (int(item["group"].split("-", 2)[1]), item["document_id"].casefold()))


def write_inventory(inventory: list[dict[str, Any]], output: Path) -> None:
    (output / "pdfs-with-tables.json").write_text(json.dumps(inventory, indent=2, ensure_ascii=False) + "\n")
    lines = [
        "# PDFs with PyMuPDF-detected tables", "",
        f"Snapshot generated: `{now_iso()}`. PDFs listed: **{len(inventory):,}**.", "",
        "This list is regenerated from the resumable `documents.jsonl` checkpoint. Page ranges are PDF page numbers containing at least one detected table.", "",
        "| Group | PDF | Document pages | Table pages | Tables | Max rows | Max columns | Multi-page chains | Longest chain |",
        "|---|---|---:|---|---:|---:|---:|---:|---:|",
    ]
    for item in inventory:
        source = pdf_link(item["source"], item["table_pages"][0])
        lines.append(
            f"| {item['group']} | {source} | {item['document_pages']:,} | {item['table_page_ranges']} | "
            f"{item['table_count']:,} | {item['max_page_table_rows']} | {item['max_page_table_columns']} | "
            f"{item['multi_page_chains']:,} | {item['longest_chain_pages']} pages / {item['longest_chain_estimated_rows']} rows |"
        )
    (output / "pdfs-with-tables.md").write_text("\n".join(lines) + "\n")


def summarize(records: dict[str, dict[str, Any]], task_count: int, output: Path) -> dict[str, Any]:
    completed = [record for record in records.values() if record.get("status") == "completed"]
    failed = [record for record in records.values() if record.get("status") == "failed"]
    group_rows: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "documents_scanned": 0, "pages_scanned": 0, "pages_with_tables": 0,
        "tables": 0, "multi_page_chains": 0, "page_errors": 0, "elapsed_seconds": 0.0,
    })
    page_tables: list[dict[str, Any]] = []
    chains: list[dict[str, Any]] = []
    for document in completed:
        group = group_rows[document["group"]]
        group["documents_scanned"] += 1
        group["pages_scanned"] += document["page_count"]
        group["pages_with_tables"] += document["pages_with_tables"]
        group["tables"] += document["table_count"]
        group["multi_page_chains"] += sum(chain["page_count"] > 1 for chain in document["chains"])
        group["page_errors"] += len(document["page_errors"])
        group["elapsed_seconds"] += document["elapsed_seconds"]
        page_tables.extend(compact_table(document, table) for table in document["tables"])
        chains.extend(compact_table(document, chain) for chain in document["chains"] if chain["page_count"] > 1)

    page_tables.sort(key=lambda table: (table["row_count"], table["column_count"]), reverse=True)
    chains.sort(key=lambda chain: (chain["estimated_data_rows"], chain["page_count"]), reverse=True)
    inventory = document_inventory(completed)
    summary = {
        "schema": SCHEMA,
        "generated_at": now_iso(),
        "status": "complete" if len(completed) + len(failed) >= task_count else "in-progress",
        "documents_discovered": task_count,
        "documents_completed": len(completed),
        "documents_failed": len(failed),
        "pages_scanned": sum(record["page_count"] for record in completed),
        "pages_with_tables": sum(record["pages_with_tables"] for record in completed),
        "tables_detected": sum(record["table_count"] for record in completed),
        "pdfs_with_tables": len(inventory),
        "page_errors": sum(len(record["page_errors"]) for record in completed),
        "elapsed_document_seconds": round(sum(record["elapsed_seconds"] for record in completed), 3),
        "groups": [
            {"group": name, **{key: round(value, 3) if isinstance(value, float) else value for key, value in values.items()}}
            for name, values in sorted(group_rows.items(), key=lambda item: int(item[0].split("-", 2)[1]))
        ],
        "longest_page_tables": page_tables[:100],
        "longest_continuation_chains": chains[:100],
        "failed_documents": [{"key": record["key"], "error": record.get("error")} for record in failed],
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    write_markdown(summary, output / "summary.md")
    write_inventory(inventory, output)
    return summary


def pdf_link(source: str, page: int) -> str:
    return f"[{Path(source).name}](<../{source}#page={page}>)"


def write_markdown(summary: dict[str, Any], path: Path) -> None:
    lines = [
        "# PyMuPDF table scan", "",
        f"Generated: `{summary['generated_at']}`. Status: **{summary['status']}**.", "",
        "PyMuPDF detects page-local tables. Cross-page chains below are inferred only when adjacent tables have matching columns, horizontal geometry, and headers.", "",
        "## Progress", "",
        f"- Documents: **{summary['documents_completed']:,}/{summary['documents_discovered']:,}** completed; **{summary['documents_failed']:,}** failed.",
        f"- Pages scanned: **{summary['pages_scanned']:,}**; pages with tables: **{summary['pages_with_tables']:,}**.",
        f"- Tables detected: **{summary['tables_detected']:,}**; page errors: **{summary['page_errors']:,}**.", "",
        "## By group", "",
        "| Group | Documents | Pages | Pages with tables | Tables | Multi-page chains | Page errors | Worker seconds |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group in summary["groups"]:
        lines.append(
            f"| {group['group']} | {group['documents_scanned']:,} | {group['pages_scanned']:,} | "
            f"{group['pages_with_tables']:,} | {group['tables']:,} | {group['multi_page_chains']:,} | "
            f"{group['page_errors']:,} | {group['elapsed_seconds']:,.1f} |"
        )
    lines += ["", "## Longest page-local tables", "", "| Group | Document | Page | Rows | Columns | Cells | Source |", "|---|---|---:|---:|---:|---:|---|"]
    for table in summary["longest_page_tables"][:50]:
        lines.append(
            f"| {table['group']} | `{table['document_id']}` | {table['page']} | {table['row_count']} | "
            f"{table['column_count']} | {table['nonempty_cells']} | {pdf_link(table['source'], table['page'])} |"
        )
    lines += ["", "## Longest inferred cross-page tables", "", "| Group | Document | Pages | Span | Estimated rows | Columns | Source |", "|---|---|---:|---:|---:|---:|---|"]
    for chain in summary["longest_continuation_chains"][:50]:
        pages = f"{chain['start_page']}–{chain['end_page']}"
        lines.append(
            f"| {chain['group']} | `{chain['document_id']}` | {pages} | {chain['page_count']} | "
            f"{chain['estimated_data_rows']} | {chain['column_count']} | {pdf_link(chain['source'], chain['start_page'])} |"
        )
    if summary["failed_documents"]:
        lines += ["", "## Failed documents", ""]
        lines.extend(f"- `{item['key']}`: {item['error']}" for item in summary["failed_documents"])
    path.write_text("\n".join(lines) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("--strategy", choices=("lines", "lines_strict", "text"), default="lines")
    parser.add_argument("--limit", type=int, help="Scan at most this many pending documents (for smoke tests).")
    parser.add_argument("--force", action="store_true", help="Append replacement scans even for completed keys.")
    parser.add_argument("--summary-only", action="store_true", help="Regenerate summaries from the existing log.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    log_path = args.output / "documents.jsonl"
    tasks = discover_tasks()
    records = load_log(log_path)
    if args.summary_only:
        summary = summarize(records, len(tasks), args.output)
        print(json.dumps({key: summary[key] for key in ("status", "documents_completed", "documents_discovered", "pages_scanned", "tables_detected")}, indent=2))
        return 0

    pending = [task for task in tasks if args.force or records.get(task.key, {}).get("status") != "completed"]
    if args.limit is not None:
        pending = pending[: args.limit]
    print(f"discovered {len(tasks):,} documents; {len(records):,} logged; scanning {len(pending):,} with {args.workers} workers")
    started = time.perf_counter()
    with log_path.open("a", buffering=1) as log_file:
        with ProcessPoolExecutor(max_workers=args.workers) as executor:
            futures = {executor.submit(scan_document, task, args.strategy): task for task in pending}
            for completed_count, future in enumerate(as_completed(futures), 1):
                task = futures[future]
                try:
                    result = future.result()
                except Exception as exc:
                    result = {
                        "schema": SCHEMA, "scanned_at": now_iso(), "key": task.key,
                        "group": task.group, "document_id": task.document_id, "source": task.source,
                        "status": "failed", "error": f"worker {type(exc).__name__}: {exc}",
                        "page_count": 0, "pages_with_tables": 0, "table_count": 0,
                        "tables": [], "chains": [], "page_errors": [], "elapsed_seconds": 0.0,
                    }
                log_file.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
                log_file.flush()
                records[result["key"]] = result
                elapsed = time.perf_counter() - started
                rate = completed_count / elapsed if elapsed else math.inf
                print(
                    f"[{completed_count:,}/{len(pending):,}] {result['key']} {result['status']} "
                    f"pages={result['page_count']:,} tables={result['table_count']:,} "
                    f"seconds={result['elapsed_seconds']:.1f} rate={rate:.2f} docs/s",
                    flush=True,
                )
                if completed_count % 25 == 0:
                    summarize(records, len(tasks), args.output)
    summary = summarize(records, len(tasks), args.output)
    print(f"wrote {log_path}, {args.output / 'summary.json'}, and {args.output / 'summary.md'}")
    print(f"status={summary['status']} documents={summary['documents_completed']}/{summary['documents_discovered']} tables={summary['tables_detected']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
