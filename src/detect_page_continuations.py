#!/usr/bin/env python3
"""Find likely list/table continuations across PDF page boundaries.

ChatGPT created this deterministic bootstrap detector on 2026-12-01. It reads
the draft per-document JSON specifications already referenced by every group's
``qc-result.json``. It does not call an LLM and does not modify source PDFs.

Outputs:

* ``page-continuation.md`` at the repository root.
* A compact ``page_continuations`` record in every group's ``qc-result.json``.
* Two continuation counters in each QC summary.

The harness specifications expose headings, paragraphs, and list items, but do
not expose a first-class table block. List results can therefore be relatively
strong structural signals; table results are deliberately called candidates
and require visual confirmation.

Usage::

    python src/detect_page_continuations.py
    python src/detect_page_continuations.py --dry-run
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote

import pymupdf


ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "page-continuation.md"
TABLE_REPORT = ROOT / "table-page-continuations.md"
SCHEMA = "page-continuations/2"
DETECTOR = "src/detect_page_continuations.py"

# A compact paragraph containing a number, amount, percentage, date, code, or
# similar token is a useful table-row signal in the current page specs.
STRUCTURED_TOKEN = re.compile(
    r"(?:[$%]|\b\d[\d,./:–—-]*\b|\b[A-Z]{1,5}[-/]?\d{2,}[A-Z0-9./-]*\b)"
)
HEADER_INTEGER = re.compile(r"(?<![A-Za-z])\d+(?![A-Za-z])")
LEADING_NONLETTER = re.compile(r"^[\s\"'“”‘’([{<,.;:!?%&*+\-/–—]+")


@dataclass(frozen=True)
class DocumentResult:
    document_id: str
    source: str
    pages: int
    bullet_item_after_pages: tuple[int, ...]
    bullet_wrapped_after_pages: tuple[int, ...]
    table_after_pages: tuple[int, ...]

    @property
    def all_after_pages(self) -> tuple[int, ...]:
        return tuple(
            sorted(
                set(self.bullet_item_after_pages)
                | set(self.bullet_wrapped_after_pages)
                | set(self.table_after_pages)
            )
        )


@dataclass(frozen=True)
class GroupResult:
    directory: Path
    documents: tuple[DocumentResult, ...]

    @property
    def candidates(self) -> tuple[DocumentResult, ...]:
        return tuple(d for d in self.documents if d.all_after_pages)


def block_values(block: Any) -> tuple[str, int, str, int]:
    """Normalize the list/dict block representations used by the specs."""
    if isinstance(block, list):
        values = list(block) + [None] * 4
        return str(values[0] or ""), int(values[1] or 0), str(values[2] or ""), int(values[3] or 0)
    if isinstance(block, dict):
        text = str(block.get("text") or "")
        return (
            str(block.get("type") or ""),
            int(block.get("level") or 0),
            text,
            int(block.get("words") or len(text.split())),
        )
    return "", 0, "", 0


def blocks(page: dict[str, Any]) -> list[tuple[str, int, str, int]]:
    return [b for raw in page.get("blocks", []) if (b := block_values(raw))[0]]


def starts_like_wrapped_text(text: str) -> bool:
    """True when the first cased character is lowercase after punctuation."""
    text = LEADING_NONLETTER.sub("", text)
    for char in text:
        if char.isalpha():
            return char.islower()
    return False


def normalized_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def matching_line_x(page: pymupdf.Page, target: str) -> float | None:
    """Return the x coordinate of the PDF line that best matches a spec block."""
    target = normalized_text(target)[:120]
    if not target:
        return None
    best_score, best_x = 0.0, None
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            text = normalized_text("".join(span.get("text", "") for span in line.get("spans", [])))
            if not text:
                continue
            score = 1.0 if target.startswith(text) or text.startswith(target) else difflib.SequenceMatcher(
                None, target[:80], text[:80], autojunk=False
            ).ratio()
            if score > best_score:
                best_score = score
                best_x = float(line.get("bbox", (0, 0, 0, 0))[0])
    return best_x if best_score >= 0.55 else None


def table_like(page: dict[str, Any]) -> bool:
    """Conservative table-like page classification from the existing spec.

    A page must contain at least eight paragraph blocks, at least six compact
    structured rows, and either explicit column evidence or many very short
    paragraph blocks. This intentionally finds directories and formularies as
    table-like because their repeated row structures require the same boundary
    review as conventional ruled tables.
    """
    paras = [b for b in blocks(page) if b[0] == "paragraph"]
    if len(paras) < 8:
        return False
    structured = sum(words <= 14 and bool(STRUCTURED_TOKEN.search(text)) for _, _, text, words in paras)
    compact = sum(words <= 8 for _, _, _, words in paras)
    ratio = structured / len(paras)
    columns = page.get("column_regions")
    has_columns = bool(columns) and columns != 0
    return structured >= 6 and ratio >= 0.25 and (has_columns or compact >= 12)


def integer_in_new_page_header(page: dict[str, Any]) -> bool:
    """Integer evidence in one of the first three heading blocks on a page."""
    return any(
        kind == "heading" and bool(HEADER_INTEGER.search(text))
        for kind, _level, text, _words in blocks(page)[:3]
    )


def analyze_spec(document_id: str, source: str, spec: dict[str, Any], pdf_path: Path) -> DocumentResult:
    pages = spec.get("page_specs") or []
    bullet_item: list[int] = []
    bullet_wrapped: list[int] = []
    table: list[int] = []
    wrapped_candidates: list[tuple[int, tuple[str, int, str, int], tuple[str, int, str, int]]] = []
    for index, (left, right) in enumerate(zip(pages, pages[1:]), start=1):
        if left.get("needs_ocr") or right.get("needs_ocr"):
            continue
        lb, rb = blocks(left), blocks(right)
        if not lb or not rb:
            continue
        if lb[-1][0] == "item" and rb[0][0] == "item" and abs(lb[-1][1] - rb[0][1]) <= 1:
            bullet_item.append(index)
        elif lb[-1][0] == "item" and rb[0][0] == "paragraph" and starts_like_wrapped_text(rb[0][2]):
            wrapped_candidates.append((index, lb[-1], rb[0]))
        if table_like(left) and table_like(right) and integer_in_new_page_header(right):
            table.append(index)
    # The spec records list nesting but ordinary paragraphs have level 0. For a
    # possible item split, verify indentation against the real PDF coordinates:
    # the first line on page N+1 must begin to the right of the item marker on N.
    if wrapped_candidates and pdf_path.exists():
        with pymupdf.open(pdf_path) as pdf:
            for index, left_item, right_paragraph in wrapped_candidates:
                left_x = matching_line_x(pdf[index - 1], left_item[2])
                right_x = matching_line_x(pdf[index], right_paragraph[2])
                if left_x is not None and right_x is not None and right_x >= left_x + 6.0:
                    bullet_wrapped.append(index)
    return DocumentResult(
        document_id=document_id,
        source=source,
        pages=int(spec.get("pages") or len(pages)),
        bullet_item_after_pages=tuple(bullet_item),
        bullet_wrapped_after_pages=tuple(bullet_wrapped),
        table_after_pages=tuple(table),
    )


def spec_path(group: Path, document: dict[str, Any]) -> Path:
    rel = document.get("provenance", {}).get("spec", {}).get("file")
    return group / rel if rel else group / "specs" / f"{document['document_id']}.json"


def analyze_group(group: Path) -> GroupResult:
    qc_path = group / "qc-result.json"
    qc = json.loads(qc_path.read_text())
    results: list[DocumentResult] = []
    for document in qc.get("documents", []):
        path = spec_path(group, document)
        if not path.exists():
            raise FileNotFoundError(f"{group.name}: missing spec for {document.get('document_id')}: {path}")
        spec = json.loads(path.read_text())
        page_specs = spec.get("page_specs") or []
        declared = int(spec.get("pages") or len(page_specs))
        if len(page_specs) != declared:
            raise ValueError(
                f"{group.name}/{path.name}: {len(page_specs)} page_specs for {declared} declared pages"
            )
        results.append(
            analyze_spec(
                str(document.get("document_id") or spec.get("document_id") or path.stem),
                str(document.get("source") or spec.get("source") or ""),
                spec,
                ROOT / str(document.get("source") or spec.get("source") or ""),
            )
        )
    return GroupResult(directory=group, documents=tuple(results))


def ranges(values: Iterable[int]) -> list[list[int]]:
    """Compress page-boundary numbers as inclusive [start, end] ranges."""
    nums = sorted(set(int(v) for v in values))
    if not nums:
        return []
    result: list[list[int]] = []
    start = end = nums[0]
    for value in nums[1:]:
        if value == end + 1:
            end = value
        else:
            result.append([start, end])
            start = end = value
    result.append([start, end])
    return result


def range_text(values: Iterable[int]) -> str:
    packed = ranges(values)
    if not packed:
        return "—"
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in packed)


def md_escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def pdf_link(document: DocumentResult) -> str:
    target = quote(document.source, safe="/")
    return f"[open PDF](<{target}>)"


def pdf_page_link(document: DocumentResult, page: int) -> str:
    target = quote(document.source, safe="/")
    return f"[page {page}](<{target}#page={page}>)"


def group_counts(group: GroupResult) -> dict[str, int]:
    docs = group.candidates
    item = sum(len(d.bullet_item_after_pages) for d in docs)
    wrapped = sum(len(d.bullet_wrapped_after_pages) for d in docs)
    table = sum(len(d.table_after_pages) for d in docs)
    unique = sum(len(d.all_after_pages) for d in docs)
    return {
        "documents": len(group.documents),
        "documents_with_candidates": len(docs),
        "bullet_item_boundaries": item,
        "bullet_wrapped_boundaries": wrapped,
        "table_boundaries": table,
        "unique_boundaries": unique,
    }


def build_report(groups: list[GroupResult], generated_at: str) -> str:
    lines = [
        "# Page continuation candidates",
        "",
        f"Generated: `{generated_at}` by `{DETECTOR}`.",
        "",
        "> **Review status:** deterministic, ChatGPT-created bootstrap analysis; unreviewed. "
        "It identifies boundaries worth checking and does not assert visual equivalence.",
        "",
        "A reported page number `N` means the structure may continue across the boundary "
        "**page N → page N+1**. A range such as `4–8` means every boundary after pages 4 through 8.",
        "",
        "## Rules",
        "",
        "- **List item → list item:** the boundary blocks are list items with compatible indentation/nesting levels.",
        "- **Wrapped indented list text:** page N ends with a list item; page N+1 starts lowercase and its PDF x-position remains indented relative to the item marker.",
        "- **Table crossing candidate:** both pages contain dense compact numeric/code-like rows and one of the first three headings on the new page contains an integer.",
        "- OCR/blank boundaries are not inferred. Current specs have no explicit table block, so table candidates need visual confirmation.",
        "",
        "## Summary",
        "",
        "| Group | Documents | With candidates | List item | Wrapped list | Integer-header table | Unique boundaries |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for group in groups:
        c = group_counts(group)
        lines.append(
            f"| {group.directory.name} | {c['documents']} | {c['documents_with_candidates']} | "
            f"{c['bullet_item_boundaries']} | {c['bullet_wrapped_boundaries']} | "
            f"{c['table_boundaries']} | {c['unique_boundaries']} |"
        )
    lines += ["", "## Wrapped lists crossing page boundaries", ""]
    for group in groups:
        docs = [d for d in group.documents if d.bullet_item_after_pages or d.bullet_wrapped_after_pages]
        if not docs:
            continue
        lines += [
            f"### {group.directory.name}",
            "",
            "| Document | File | List item → item | Wrapped indented list text |",
            "|---|---|---:|---:|",
        ]
        for doc in docs:
            lines.append(
                f"| `{md_escape(doc.document_id)}` | {pdf_link(doc)} | "
                f"{range_text(doc.bullet_item_after_pages)} | "
                f"{range_text(doc.bullet_wrapped_after_pages)} |"
            )
        lines.append("")

    lines += ["", "## Tables crossing page boundaries", ""]
    for group in groups:
        docs = [d for d in group.documents if d.table_after_pages]
        if not docs:
            continue
        lines += [
            f"### {group.directory.name}",
            "",
            "| Document | File | Boundary after pages with integer evidence in new-page header |",
            "|---|---|---:|",
        ]
        for doc in docs:
            lines.append(
                f"| `{md_escape(doc.document_id)}` | {pdf_link(doc)} | {range_text(doc.table_after_pages)} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def build_table_report(groups: list[GroupResult], generated_at: str) -> str:
    total = sum(len(d.table_after_pages) for g in groups for d in g.documents)
    lines = [
        "# Tables crossing page boundaries",
        "",
        f"Generated: `{generated_at}` by `{DETECTOR}`.",
        "",
        f"This report contains **{total:,}** detected table boundary candidates. Each boundary has links to the "
        "complete PDF, the page where the table ends, and the new page where it appears to continue.",
        "",
        "> **Review status:** deterministic, ChatGPT-created bootstrap analysis; unreviewed. "
        "A boundary requires table-like row structure on both pages and an integer in one of the first three headings on the new page.",
        "",
    ]
    for group in groups:
        docs = [d for d in group.documents if d.table_after_pages]
        if not docs:
            continue
        lines += [
            f"## {group.directory.name}",
            "",
            "| Document | PDF | Table ends | Continues on |",
            "|---|---|---:|---:|",
        ]
        for doc in docs:
            for page in doc.table_after_pages:
                lines.append(
                    f"| `{md_escape(doc.document_id)}` | {pdf_link(doc)} | "
                    f"{pdf_page_link(doc, page)} | {pdf_page_link(doc, page + 1)} |"
                )
        lines.append("")
    return "\n".join(lines) + "\n"


def qc_note(group: GroupResult, generated_at: str) -> dict[str, Any]:
    c = group_counts(group)
    documents = []
    for doc in group.candidates:
        documents.append(
            {
                "document_id": doc.document_id,
                "source": doc.source,
                "source_file_url": "../" + quote(doc.source, safe="/"),
                "bullet_item_after_page_ranges": ranges(doc.bullet_item_after_pages),
                "bullet_wrapped_indented_after_page_ranges": ranges(doc.bullet_wrapped_after_pages),
                "table_candidate_after_page_ranges": ranges(doc.table_after_pages),
            }
        )
    return {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "detector": DETECTOR,
        "report": "../page-continuation.md",
        "table_boundary_report": "../table-page-continuations.md",
        "status": "deterministic-candidates-unreviewed",
        "created_by": "ChatGPT",
        "boundary_semantics": "N means page N may continue onto page N+1; ranges are inclusive boundary-page ranges",
        "limitations": "Table blocks are not explicit in the current specs; table results require dense row structure plus integer evidence in a new-page heading and still require visual confirmation.",
        **c,
        "documents": documents,
    }


def write_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n")
    temporary.replace(path)


def update_qc(group: GroupResult, generated_at: str) -> None:
    path = group.directory / "qc-result.json"
    qc = json.loads(path.read_text())
    note = qc_note(group, generated_at)
    qc["page_continuations"] = note
    summary = qc.setdefault("summary", {})
    summary["page_continuation_boundaries"] = note["unique_boundaries"]
    summary["documents_with_page_continuations"] = note["documents_with_candidates"]
    write_json(path, qc)


def group_directories() -> list[Path]:
    return sorted(
        (d for d in ROOT.glob("group-*") if (d / "qc-result.json").exists()),
        key=lambda d: int(d.name.split("-", 2)[1]),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="analyze and print totals without writing files")
    args = parser.parse_args()

    groups = [analyze_group(group) for group in group_directories()]
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    total_docs = sum(len(g.documents) for g in groups)
    total_candidates = sum(len(g.candidates) for g in groups)
    total_boundaries = sum(group_counts(g)["unique_boundaries"] for g in groups)
    print(
        f"{len(groups)} groups, {total_docs} documents, "
        f"{total_candidates} documents with {total_boundaries} continuation boundaries"
    )
    if args.dry_run:
        return 0
    REPORT.write_text(build_report(groups, generated_at))
    TABLE_REPORT.write_text(build_table_report(groups, generated_at))
    for group in groups:
        update_qc(group, generated_at)
    print(f"wrote {REPORT}, {TABLE_REPORT}, and updated {len(groups)} qc-result.json files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
