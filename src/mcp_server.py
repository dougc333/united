"""MCP server (stdio) exposing grouping, table extraction, and page-HTML tools under src/.

Slow scripts run as detached background jobs tracked in mcp-jobs/<id>/.
Run with: bin/py src/mcp_server.py
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

from mcp.server.mcpserver import MCPServer

ROOT = Path(__file__).resolve().parents[1]
PY = next(
    (p for p in (os.environ.get("UNITED_PY"), str(ROOT / ".venv-united/bin/python")) if p and Path(p).exists()),
    "python3",
)
JOBS = ROOT / "mcp-jobs"
OUT = ROOT / "table-extraction"
ENGINES = ("pymupdf", "docling", "mineru", "both")

# name -> (script path relative to ROOT, fixed leading args)
SCRIPTS: dict[str, tuple[str, list[str]]] = {
    "group_scan": ("src/make_60_groups/scan.py", []),
    "group_report": ("src/make_60_groups/groups.py", ["report"]),
    "group_summary": ("src/make_60_groups/groups.py", ["summary"]),
    "extract_tables": ("src/table/extract.py", []),
    "merge_tables": ("src/table/merge.py", []),
    "scan_pymupdf_tables": ("src/table/scan_compare.py", ["scan"]),
    "compare_engines": ("src/table/scan_compare.py", ["compare"]),
}

mcp = MCPServer("united-src")


# ---------------------------------------------------------------- job helpers
def _is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _job_state(job_id: str) -> dict | None:
    d = JOBS / job_id
    if not (d / "job.json").exists():
        return None
    meta = json.loads((d / "job.json").read_text())
    code = (d / "exit").read_text().strip() if (d / "exit").exists() else None
    if code is None:
        meta["status"] = "running" if _is_alive(meta["pid"]) else "stopped"
    else:
        meta["status"] = "done" if code == "0" else f"failed (exit {code})"
    return meta


def _tail(path: Path, n: int) -> str:
    if not path.exists():
        return ""
    lines = path.read_text(errors="replace").replace("\r", "\n").splitlines()
    return "\n".join(lines[-n:])


def _quote(s: str) -> str:
    return "'" + s.replace("'", "'\\''") + "'"


def _flags(**kw) -> list[str]:
    out: list[str] = []
    for k, v in kw.items():
        if v in (None, False, "", 0):
            continue
        out.append("--" + k.replace("_", "-"))
        if v is not True:
            out.append(str(v))
    return out


def _start(script: str, extra_args: list[str] | None = None) -> str:
    if script not in SCRIPTS:
        return f"unknown script '{script}'. Known: {', '.join(SCRIPTS)}"
    rel_path, base_args = SCRIPTS[script]
    args = [*base_args, *(str(a) for a in (extra_args or []))]
    cmd = [PY, "-u", str(ROOT / rel_path), *args]
    jid = f"{time.strftime('%Y%m%d-%H%M%S')}-{script}"
    d = JOBS / jid
    d.mkdir(parents=True, exist_ok=True)
    shell_cmd = f'{" ".join(map(_quote, cmd))} > {_quote(str(d / "log"))} 2>&1; echo $? > {_quote(str(d / "exit"))}'
    proc = subprocess.Popen(
        ["/bin/sh", "-c", shell_cmd], cwd=ROOT, start_new_session=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    (d / "job.json").write_text(json.dumps({"id": jid, "script": script, "args": args, "pid": proc.pid, "started": time.time()}))
    return f"started job {jid}. Poll with job_status('{jid}')."


# ---------------------------------------------------------------- job tools
@mcp.tool()
async def list_scripts() -> str:
    """List scripts under src/ that can be launched as background jobs."""
    return "\n".join(f"{k}: {path} {' '.join(args)}".strip() for k, (path, args) in SCRIPTS.items())


@mcp.tool()
async def job_status(job_id: str, tail_lines: int = 8) -> str:
    """Check job status (running / done / failed) and the tail of its log."""
    meta = _job_state(job_id)
    if not meta:
        return f"no job '{job_id}'. See list_jobs."
    mins = (time.time() - meta["started"]) / 60
    return f"{meta['id']}: {meta['status']} after {mins:.1f} min\n{_tail(JOBS / job_id / 'log', min(max(tail_lines, 1), 60))}"


@mcp.tool()
async def list_jobs(limit: int = 10) -> str:
    """List the most recent background jobs and their status."""
    ids = sorted((p.name for p in JOBS.glob("*") if (p / "job.json").exists()), reverse=True)[:max(limit, 1)]
    return "\n".join(f"{i}: {_job_state(i)['status']}" for i in ids) or "no jobs yet"


@mcp.tool()
async def stop_job(job_id: str) -> str:
    """Terminate a running background job's process group."""
    meta = _job_state(job_id)
    if not meta:
        return f"no job '{job_id}'"
    if meta["status"] != "running":
        return f"{job_id} is not running ({meta['status']})"
    try:
        os.killpg(os.getpgid(meta["pid"]), signal.SIGTERM)
    except OSError as e:
        return f"could not stop: {e}"
    return f"stop signal sent to {job_id}"


# ---------------------------------------------------------------- grouping tools
@mcp.tool()
async def group_scan() -> str:
    """Start the PDF feature scan (writes similar_harness_features.json)."""
    return _start("group_scan")


@mcp.tool()
async def group_report() -> str:
    """Generate similar_harness_spec.md from similar_harness_features.json."""
    return _start("group_report")


@mcp.tool()
async def group_summary() -> str:
    """Print grouping summary, repeatability check, and folder verification."""
    return _start("group_summary")


# ---------------------------------------------------------------- table tools
@mcp.tool()
async def extract_tables(
    engine: str = "pymupdf", groups: str = "", limit: int = 0, workers: int = 0,
    force: bool = False, layout_only: bool = False, no_postprocess: bool = False,
) -> str:
    """Run table extraction into table-extraction/<engine>/<group>/<pdf>/."""
    if engine not in ENGINES:
        return f"engine must be one of {', '.join(ENGINES)}"
    if groups and not re.fullmatch(r"\d{2}(\s*,\s*\d{2})*", groups):
        return "groups must be two-digit numbers separated by commas, e.g. '01,02'"
    return _start("extract_tables", _flags(
        engine=engine, groups=groups.replace(" ", ""), limit=limit, workers=workers,
        force=force, layout_only=layout_only, no_postprocess=no_postprocess,
    ))


@mcp.tool()
async def merge_tables(engine: str = "both", limit: int = 0) -> str:
    """Join multi-page tables and write table-extraction/index.{csv,json}."""
    if engine not in ENGINES:
        return f"engine must be one of {', '.join(ENGINES)}"
    return _start("merge_tables", _flags(engine=engine, limit=limit))


@mcp.tool()
async def compare_engines() -> str:
    """Compare PyMuPDF vs Docling outputs (writes comparison.md and comparison.csv)."""
    return _start("compare_engines")


@mcp.tool()
async def scan_pymupdf_tables() -> str:
    """Scan corpus PDFs for PyMuPDF-detected tables."""
    return _start("scan_pymupdf_tables")


@mcp.tool()
async def page_html(pdf: str, page: int, mode: str = "overlay") -> str:
    """Render one PDF page to a self-contained HTML file under page-html/."""
    p = (ROOT / pdf).resolve()
    if not p.is_relative_to((ROOT / "pdfs").resolve()) or p.suffix.lower() != ".pdf" or not p.is_file():
        return "pdf must be a .pdf under pdfs/"
    out = ROOT / "page-html" / f"{p.stem}-p{page}-{mode}.html"
    out.parent.mkdir(exist_ok=True)
    r = subprocess.run([PY, str(ROOT / "src" / "page_html.py"), str(p), str(page), "--mode", mode, "--out", str(out)],
                       capture_output=True, text=True, timeout=120)
    return r.stdout.strip() if r.returncode == 0 else f"failed: {(r.stderr.strip().splitlines() or ['?'])[-1]}"


@mcp.tool()
async def table_status() -> str:
    """Summarize extracted PDFs, tables, and merged chains currently on disk."""
    lines = []
    for eng in ("pymupdf", "docling", "mineru"):
        metas = list((OUT / eng).glob("*/*/tables.json"))
        tables = sum(len(json.loads(m.read_text()).get("tables", [])) for m in metas)
        merged = len(list((OUT / eng).glob("*/*/merged/merged.json")))
        lines.append(f"{eng}: {len(metas)} PDFs, {tables} tables, {merged} PDFs with merged tables")
    idx = OUT / "index.csv"
    lines.append(f"index.csv: {time.strftime('%Y-%m-%d %H:%M', time.localtime(idx.stat().st_mtime))}" if idx.exists() else "index.csv: not written")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
