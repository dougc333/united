"""Temporal activities for table extraction and cross-page merging (src/table/{extract,merge}.py)."""
from __future__ import annotations

import sys
from pathlib import Path

from temporalio import activity

TABLE_SRC = Path(__file__).resolve().parent.parent / "src" / "table"
sys.path.insert(0, str(TABLE_SRC))


@activity.defn
def table_tasks(groups: list[str], limit: int) -> list[dict]:
    """Return PDFs with detected tables in the given groups, sorted by group and name."""
    import extract

    return extract.tasks(limit or None, tuple(f"group-{g.strip()}" for g in groups))


@activity.defn
def extract_pdf(engine: str, task: dict, force: bool, layout_only: bool) -> dict:
    """Extract tables from one PDF with PyMuPDF, Docling, or MinerU."""
    import extract

    jobs = {"pymupdf": extract.pymupdf_job, "docling": extract.docling_job, "mineru": extract.mineru_job}
    result = jobs[engine](task, force, layout_only)
    return {
        "tables": result.get("tables", 0),
        "errors": result.get("errors", 0),
        "skipped": bool(result.get("skipped")),
    }


@activity.defn
def join_tables(engine: str, limit: int) -> str:
    """Join multi-page tables and rebuild table-extraction/index.{csv,json}."""
    import merge

    merge.postprocess(engine, limit or None)
    return "joined"
