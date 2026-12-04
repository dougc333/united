#!/usr/bin/env python3
"""Summarize table-like page structures across the 30 document groups.

The current harness flattens source tables into headings and paragraph blocks;
it does not emit HTML ``table``/``tr``/``td`` elements or first-class table
blocks in the page specs.  This scanner therefore reports deterministic
*candidates*, not exact semantic tables:

* table-like pages use the same dense compact numeric/code-row rule as
  ``detect_page_continuations.py``;
* a table-like run is a consecutive range of table-like pages;
* a strict cross-page chain additionally requires an integer in one of the
  first three headings of each continuation page;
* row candidates are compact paragraph blocks, not proven table rows.

It reads only existing ``qc-result.json`` and specification files. No PDF is
reprocessed and no LLM is called.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any, Iterable
from urllib.parse import quote


ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "table-stats.md"
DATA = ROOT / "table-stats.json"
SCHEMA = "table-stats/1"
STRUCTURED_TOKEN = re.compile(
    r"(?:[$%]|\b\d[\d,./:–—-]*\b|\b[A-Z]{1,5}[-/]?\d{2,}[A-Z0-9./-]*\b)"
)
HEADER_INTEGER = re.compile(r"(?<![A-Za-z])\d+(?![A-Za-z])")


def block_values(block: Any) -> tuple[str, int, str, int]:
    if isinstance(block, list):
        values = list(block) + [None] * 4
        return str(values[0] or ""), int(values[1] or 0), str(values[2] or ""), int(values[3] or 0)
    if isinstance(block, dict):
        text = str(block.get("text") or "")
        return str(block.get("type") or ""), int(block.get("level") or 0), text, int(block.get("words") or len(text.split()))
    return "", 0, "", 0


def page_blocks(page: dict[str, Any]) -> list[tuple[str, int, str, int]]:
    return [value for raw in page.get("blocks", []) if (value := block_values(raw))[0]]


def page_metrics(page: dict[str, Any]) -> dict[str, Any]:
    blocks = page_blocks(page)
    paragraphs = [block for block in blocks if block[0] == "paragraph"]
    # Keep the continuation detector's <=8-word density rule exactly aligned.
    # The wider <=14-word count is retained only as a useful row-candidate
    # estimate for reporting.
    dense_compact = sum(words <= 8 for _, _, _, words in paragraphs)
    compact = sum(words <= 14 for _, _, _, words in paragraphs)
    structured = sum(words <= 14 and bool(STRUCTURED_TOKEN.search(text)) for _, _, text, words in paragraphs)
    ratio = structured / len(paragraphs) if paragraphs else 0.0
    columns = page.get("column_regions")
    table_like = (
        len(paragraphs) >= 8
        and structured >= 6
        and ratio >= 0.25
        and ((bool(columns) and columns != 0) or dense_compact >= 12)
    )
    integer_header = any(kind == "heading" and HEADER_INTEGER.search(text) for kind, _, text, _ in blocks[:3])
    return {
        "table_like": table_like,
        "row_candidates": compact,
        "structured_row_candidates": structured,
        "paragraph_blocks": len(paragraphs),
        "integer_header": bool(integer_header),
    }


def consecutive_runs(values: Iterable[int]) -> list[tuple[int, int]]:
    numbers = sorted(set(values))
    if not numbers:
        return []
    runs: list[tuple[int, int]] = []
    start = end = numbers[0]
    for number in numbers[1:]:
        if number == end + 1:
            end = number
        else:
            runs.append((start, end))
            start = end = number
    runs.append((start, end))
    return runs


def boundary_chains(boundaries: Iterable[int]) -> list[tuple[int, int]]:
    """Boundary N means page N -> N+1, so a boundary run adds one page."""
    return [(start, end + 1) for start, end in consecutive_runs(boundaries)]


def percentile(values: list[int], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    lower, upper = int(index), min(int(index) + 1, len(ordered) - 1)
    weight = index - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def span_distribution(values: list[int]) -> dict[str, int]:
    """Compact, stable bins for candidate page-span reporting."""
    return {
        "1": sum(value == 1 for value in values),
        "2": sum(value == 2 for value in values),
        "3-5": sum(3 <= value <= 5 for value in values),
        "6-10": sum(6 <= value <= 10 for value in values),
        "11-25": sum(11 <= value <= 25 for value in values),
        "26-50": sum(26 <= value <= 50 for value in values),
        "51+": sum(value >= 51 for value in values),
    }


def spec_path(group: Path, document: dict[str, Any]) -> Path:
    relative = document.get("provenance", {}).get("spec", {}).get("file")
    return group / relative if relative else group / "specs" / f"{document['document_id']}.json"


def link(source: str, page: int | None = None) -> str:
    suffix = f"#page={page}" if page else ""
    return f"[open](<{quote(source, safe='/')}{suffix}>)"


def analyze_document(group: Path, document: dict[str, Any]) -> dict[str, Any]:
    path = spec_path(group, document)
    spec = json.loads(path.read_text())
    pages = spec.get("page_specs") or []
    metrics = [page_metrics(page) for page in pages]
    table_pages = [index for index, metric in enumerate(metrics, 1) if metric["table_like"]]
    runs = consecutive_runs(table_pages)
    boundaries = [
        page
        for page in range(1, len(metrics))
        if metrics[page - 1]["table_like"] and metrics[page]["table_like"] and metrics[page]["integer_header"]
    ]
    chains = boundary_chains(boundaries)
    row_counts = [metrics[page - 1]["row_candidates"] for page in table_pages]
    structured_counts = [metrics[page - 1]["structured_row_candidates"] for page in table_pages]
    source = str(document.get("source") or spec.get("source") or "")
    stem = str(document.get("document_id") or spec.get("document_id") or path.stem)
    return {
        "document_id": stem,
        "source": source,
        "pages": len(pages),
        "table_like_pages": len(table_pages),
        "table_like_runs": len(runs),
        "multi_page_runs": sum(end > start for start, end in runs),
        "max_run_span": max((end - start + 1 for start, end in runs), default=0),
        "strict_boundaries": len(boundaries),
        "strict_chains": len(chains),
        "max_strict_span": max((end - start + 1 for start, end in chains), default=0),
        "row_candidates": sum(row_counts),
        "structured_row_candidates": sum(structured_counts),
        "row_counts": row_counts,
        "runs": [{"start_page": start, "end_page": end, "span_pages": end - start + 1} for start, end in runs],
        "strict_chain_ranges": [{"start_page": start, "end_page": end, "span_pages": end - start + 1} for start, end in chains],
        "densest_pages": sorted(
            ({"page": page, "row_candidates": metrics[page - 1]["row_candidates"],
              "structured_row_candidates": metrics[page - 1]["structured_row_candidates"]} for page in table_pages),
            key=lambda item: item["row_candidates"], reverse=True,
        )[:5],
    }


def aggregate(name: str, documents: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [count for document in documents for count in document["row_counts"]]
    run_spans = [run["span_pages"] for document in documents for run in document["runs"]]
    strict_spans = [chain["span_pages"] for document in documents for chain in document["strict_chain_ranges"]]
    return {
        "group": name,
        "documents": len(documents),
        "pages": sum(document["pages"] for document in documents),
        "documents_with_table_like_pages": sum(document["table_like_pages"] > 0 for document in documents),
        "table_like_pages": sum(document["table_like_pages"] for document in documents),
        "table_like_runs": sum(document["table_like_runs"] for document in documents),
        "multi_page_runs": sum(document["multi_page_runs"] for document in documents),
        "max_run_span": max((document["max_run_span"] for document in documents), default=0),
        "run_span_distribution": span_distribution(run_spans),
        "strict_boundaries": sum(document["strict_boundaries"] for document in documents),
        "strict_chains": sum(document["strict_chains"] for document in documents),
        "max_strict_span": max((document["max_strict_span"] for document in documents), default=0),
        "strict_span_distribution": span_distribution(strict_spans),
        "row_candidates": sum(document["row_candidates"] for document in documents),
        "structured_row_candidates": sum(document["structured_row_candidates"] for document in documents),
        "rows_per_table_like_page_median": round(median(rows), 1) if rows else 0,
        "rows_per_table_like_page_mean": round(sum(rows) / len(rows), 1) if rows else 0,
        "rows_per_table_like_page_p95": round(percentile(rows, 0.95), 1),
        "rows_per_table_like_page_max": max(rows, default=0),
    }


def main() -> int:
    groups = sorted(
        (path for path in ROOT.glob("group-*") if (path / "qc-result.json").exists()),
        key=lambda path: int(path.name.split("-", 2)[1]),
    )
    document_results: dict[str, list[dict[str, Any]]] = {}
    for group in groups:
        qc = json.loads((group / "qc-result.json").read_text())
        document_results[group.name] = [analyze_document(group, document) for document in qc.get("documents", [])]
        print(f"{group.name}: {len(document_results[group.name])} documents")

    group_stats = [aggregate(group, documents) for group, documents in document_results.items()]
    all_documents = [document for documents in document_results.values() for document in documents]
    total = aggregate("all-30-groups", all_documents)
    longest = sorted(
        ({"group": group, "document_id": document["document_id"], "source": document["source"], **chain}
         for group, documents in document_results.items() for document in documents for chain in document["strict_chain_ranges"]),
        key=lambda item: item["span_pages"], reverse=True,
    )[:30]
    densest = sorted(
        ({"group": group, "document_id": document["document_id"], "source": document["source"], **page}
         for group, documents in document_results.items() for document in documents for page in document["densest_pages"]),
        key=lambda item: item["row_candidates"], reverse=True,
    )[:30]
    generated_at = datetime.now().astimezone().isoformat(timespec="seconds")
    payload = {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "detector": "src/table_stats.py",
        "status": "deterministic-candidates-unreviewed",
        "limitations": {
            "exact_tables": "Unavailable: current HTML/specs contain no first-class table blocks.",
            "rows": "Row candidates are compact paragraph blocks, not proven table rows.",
            "columns": "Not reported: column_regions describes page layout, not table columns.",
        },
        "total": total,
        "groups": group_stats,
        "longest_strict_chains": longest,
        "densest_candidate_pages": densest,
    }
    DATA.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")

    lines = [
        "# Table-like structure statistics",
        "",
        f"Generated: `{generated_at}` by `src/table_stats.py`.",
        "",
        "> **Important:** the current harness emits no first-class table blocks and no HTML table elements. "
        "These are deterministic, unreviewed candidates. Row counts are compact paragraph-block candidates, not exact semantic rows.",
        "",
        "## Overall",
        "",
        f"- **30 groups, {total['documents']:,} documents, {total['pages']:,} pages scanned.**",
        f"- **{total['table_like_pages']:,} table-like pages** in {total['documents_with_table_like_pages']:,} documents.",
        f"- **{total['table_like_runs']:,} table-like page runs**; {total['multi_page_runs']:,} span more than one page; longest run: {total['max_run_span']:,} pages.",
        "- Candidate run spans: " + ", ".join(f"**{label} pages:** {count:,}" for label, count in total["run_span_distribution"].items()) + ".",
        f"- **{total['strict_boundaries']:,} strict cross-page boundaries** forming {total['strict_chains']:,} chains; longest strict chain: {total['max_strict_span']:,} pages.",
        "- Strict-chain spans: " + ", ".join(f"**{label} pages:** {count:,}" for label, count in total["strict_span_distribution"].items()) + ".",
        f"- **{total['row_candidates']:,} row candidates** ({total['structured_row_candidates']:,} contain numeric/code structure).",
        f"- Row candidates per table-like page: mean **{total['rows_per_table_like_page_mean']}**, median **{total['rows_per_table_like_page_median']}**, p95 **{total['rows_per_table_like_page_p95']}**, max **{total['rows_per_table_like_page_max']}**.",
        "",
        "## By group",
        "",
        "| Group | Docs | Pages | Table-like pages | Docs with candidates | Runs | Multi-page runs | Strict chains | Strict boundaries | Max strict span | Row candidates | Rows/page median | p95 | max |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for stat in group_stats:
        lines.append(
            f"| {stat['group']} | {stat['documents']:,} | {stat['pages']:,} | {stat['table_like_pages']:,} | "
            f"{stat['documents_with_table_like_pages']:,} | {stat['table_like_runs']:,} | {stat['multi_page_runs']:,} | "
            f"{stat['strict_chains']:,} | {stat['strict_boundaries']:,} | {stat['max_strict_span']:,} | "
            f"{stat['row_candidates']:,} | {stat['rows_per_table_like_page_median']} | "
            f"{stat['rows_per_table_like_page_p95']} | {stat['rows_per_table_like_page_max']} |"
        )
    lines += ["", "## Longest strict cross-page chains", "", "| Group | Document | Pages | Span | Source |", "|---|---|---:|---:|---|"]
    for item in longest:
        pages = f"{item['start_page']}–{item['end_page']}"
        lines.append(f"| {item['group']} | `{item['document_id']}` | {pages} | {item['span_pages']:,} | {link(item['source'], item['start_page'])} |")
    lines += ["", "## Densest candidate pages", "", "| Group | Document | Page | Row candidates | Structured | Source |", "|---|---|---:|---:|---:|---|"]
    for item in densest:
        lines.append(
            f"| {item['group']} | `{item['document_id']}` | {item['page']} | {item['row_candidates']} | "
            f"{item['structured_row_candidates']} | {link(item['source'], item['page'])} |"
        )
    lines += [
        "", "## Interpretation", "",
        "- A **table-like page** has dense compact paragraphs with numeric/code structure.",
        "- A **run** is any consecutive sequence of table-like pages and may represent a directory, formulary, or repeated structured list rather than one table.",
        "- A **strict chain** requires table-like structure on both sides of each boundary and integer evidence in the continuation page's first three headings.",
        "- Exact table count, exact row count, and table-column count require a new PDF geometry/table-detection pass; the current extraction artifacts cannot support those claims.",
    ]
    REPORT.write_text("\n".join(lines) + "\n")
    print(f"wrote {REPORT} and {DATA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
