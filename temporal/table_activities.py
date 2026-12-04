"""Activities for the table-extraction workflow. They call the existing code in src/table (nothing is re-implemented here).

Run the worker with bin/py (united/.venv-united or the legacy geha venv): needs temporalio, PyMuPDF and Docling.
"""
import sys
from pathlib import Path

from temporalio import activity

TABLE_SRC = Path(__file__).resolve().parent.parent / "src" / "table"
sys.path.insert(0, str(TABLE_SRC))


@activity.defn
def table_tasks(groups: list[str], limit: int) -> list[dict]:
    """PDFs with tables (from pymupdf-table-scan) in the given groups, e.g. ["01", "02"], sorted by group and name."""
    import extract_tables as X
    return X.tasks(limit or None, tuple(f"group-{g.strip()}" for g in groups))


@activity.defn
def extract_pdf(engine: str, task: dict, force: bool, layout_only: bool) -> dict:
    """Extract the tables of one PDF with one engine into table-extraction/<engine>/<group>/<pdf>/. Resumable: skips finished PDFs."""
    import extract_tables as X
    job = {"pymupdf": X.pymupdf_job, "docling": X.docling_job, "mineru": X.mineru_job}[engine]
    r = job(task, force, layout_only)
    return {"tables": r.get("tables", 0), "errors": r.get("errors", 0), "skipped": bool(r.get("skipped"))}


@activity.defn
def join_tables(engine: str, limit: int) -> str:
    """Join tables that continue across a page break and rewrite table-extraction/index.csv/json (merge_tables.postprocess)."""
    import merge_tables
    merge_tables.postprocess(engine, limit or None)
    return "joined"
