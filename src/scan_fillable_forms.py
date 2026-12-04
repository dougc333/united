#!/usr/bin/env python3
"""Inventory interactive PDF forms across the 30 United group manifests."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

import pymupdf


ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "fillable-forms.md"
DATA = ROOT / "fillable-forms.json"


def manifest_documents() -> dict[Path, set[str]]:
    documents: dict[Path, set[str]] = defaultdict(set)
    for manifest in sorted(ROOT.glob("group-*/files.txt")):
        group = manifest.parent.name
        for raw in manifest.read_text(errors="replace").splitlines():
            raw = raw.strip()
            if raw:
                documents[(ROOT / raw).resolve()].add(group)
    return documents


def xref_number(value: str) -> int | None:
    match = re.match(r"(\d+)\s+0\s+R", value)
    return int(match.group(1)) if match else None


def form_dictionary(doc: pymupdf.Document) -> tuple[bool, bool]:
    """Return (has AcroForm dictionary, has XFA entry)."""
    try:
        kind, value = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
    except Exception:
        return False, False
    if kind == "null":
        return False, False
    has_acroform = True
    has_xfa = False
    if kind == "xref":
        xref = xref_number(value)
        if xref:
            try:
                xfa_kind, _ = doc.xref_get_key(xref, "XFA")
                has_xfa = xfa_kind != "null"
            except Exception:
                pass
    elif "/XFA" in value:
        has_xfa = True
    return has_acroform, has_xfa


def scan_pdf(path: Path, groups: set[str]) -> dict:
    result = {
        "path": str(path),
        "relative_path": str(path.relative_to(ROOT)),
        "groups": sorted(groups),
        "page_count": 0,
        "has_acroform": False,
        "has_xfa": False,
        "widget_count": 0,
        "widget_pages": [],
        "field_types": {},
        "error": None,
    }
    try:
        with pymupdf.open(path) as doc:
            result["page_count"] = doc.page_count
            has_acroform, has_xfa = form_dictionary(doc)
            result["has_acroform"] = bool(has_acroform or doc.is_form_pdf)
            result["has_xfa"] = has_xfa
            if result["has_acroform"]:
                types: Counter[str] = Counter()
                pages: list[dict] = []
                for page_number, page in enumerate(doc, start=1):
                    widgets = list(page.widgets() or [])
                    if not widgets:
                        continue
                    pages.append({"page": page_number, "widgets": len(widgets)})
                    for widget in widgets:
                        types[widget.field_type_string or "unknown"] += 1
                result["widget_pages"] = pages
                result["widget_count"] = sum(item["widgets"] for item in pages)
                result["field_types"] = dict(sorted(types.items()))
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def label(path: str) -> str:
    return unquote(Path(path).stem).replace("_", " ").replace("-", " ")


def write_reports(records: list[dict]) -> None:
    interactive = [r for r in records if r["widget_count"] > 0]
    xfa = [r for r in records if r["has_xfa"]]
    dictionaries = [r for r in records if r["has_acroform"]]
    errors = [r for r in records if r["error"]]
    field_types: Counter[str] = Counter()
    for record in interactive:
        field_types.update(record["field_types"])

    payload = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "documents_scanned": len(records),
        "interactive_pdfs": len(interactive),
        "acroform_pdfs": len(dictionaries),
        "xfa_pdfs": len(xfa),
        "total_widgets": sum(r["widget_count"] for r in interactive),
        "field_types": dict(sorted(field_types.items())),
        "errors": len(errors),
        "documents": records,
    }
    DATA.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")

    lines = [
        "# Fillable PDF forms across the 30 groups",
        "",
        "This report detects embedded interactive PDF fields. A visually blank or printable form with no widgets is a flattened form and is not counted as interactive.",
        "",
        f"- Unique PDFs scanned: **{len(records):,}**",
        f"- PDFs with interactive widgets: **{len(interactive):,}**",
        f"- PDFs with an AcroForm dictionary: **{len(dictionaries):,}**",
        f"- PDFs with an XFA entry: **{len(xfa):,}**",
        f"- Interactive widgets: **{payload['total_widgets']:,}**",
        f"- Scan errors: **{len(errors):,}**",
        "",
        "## Field types",
        "",
    ]
    if field_types:
        lines.extend(f"- {name}: **{count:,}**" for name, count in field_types.most_common())
    else:
        lines.append("- No interactive fields detected.")

    by_group: dict[str, list[dict]] = defaultdict(list)
    for record in interactive:
        for group in record["groups"]:
            by_group[group].append(record)
    for group in sorted(by_group):
        items = sorted(by_group[group], key=lambda r: r["path"].lower())
        lines.extend(["", f"## {group} — {len(items)} interactive PDFs", ""])
        for item in items:
            page_text = ", ".join(
                f"p{entry['page']} ({entry['widgets']})" for entry in item["widget_pages"]
            )
            types = ", ".join(f"{name}: {count}" for name, count in item["field_types"].items())
            lines.append(
                f"- [{label(item['path'])}](<{item['path']}>) — **{item['widget_count']} fields**; "
                f"pages: {page_text}; types: {types}"
            )

    if xfa:
        lines.extend(["", "## XFA forms", ""])
        for item in sorted(xfa, key=lambda r: r["path"].lower()):
            lines.append(f"- [{label(item['path'])}](<{item['path']}>)")
    if errors:
        lines.extend(["", "## Scan errors", ""])
        for item in errors:
            lines.append(f"- `{item['relative_path']}` — {item['error']}")

    REPORT.write_text("\n".join(lines) + "\n")


def main() -> None:
    documents = manifest_documents()
    records = [scan_pdf(path, groups) for path, groups in sorted(documents.items())]
    write_reports(records)
    summary = json.loads(DATA.read_text())
    print(json.dumps({key: value for key, value in summary.items() if key != "documents"}, indent=2))


if __name__ == "__main__":
    main()
