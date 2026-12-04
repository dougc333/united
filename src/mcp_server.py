"""MCP server (stdio) that exposes the scripts under src/ as tool calls: grouping (src/make_60_groups) and table extraction (src/table).

Every tool returns a few lines, never table or PDF text, so the agent's context stays small. Anything slow (Docling, the full
scans) runs as a detached background job that writes to a log file; start it, then poll with job_status. Jobs survive this server
restarting because their state lives in mcp-jobs/<id>/ (pid, command, log, exit code).

Run with:  bin/py src/mcp_server.py   (united/.venv-united, or $UNITED_PY). The scripts it starts use the same interpreter.
"""
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

from mcp.server.mcpserver import MCPServer

ROOT = Path(__file__).resolve().parents[1]
PY = next((p for p in (os.environ.get("UNITED_PY"), str(ROOT / ".venv-united/bin/python"), "/Users/dc/geha/.venv/bin/python") if p and Path(p).exists()), "python3")   # last: legacy geha venv
JOBS = ROOT / "mcp-jobs"
OUT = ROOT / "table-extraction"
ENGINES = ("pymupdf", "docling", "mineru", "both")

SCRIPTS = {   # name -> path relative to ROOT; only these can be run
    "group_scan": "src/make_60_groups/similar_harness_scan.py",
    "group_report": "src/make_60_groups/similar_harness_report.py",
    "group_summary": "src/make_60_groups/similar_harness_groups.py",
    "extract_tables": "src/table/extract_tables.py",
    "merge_tables": "src/table/merge_tables.py",
    "compare_engines": "src/table/compare_table_engines.py",
    "scan_pymupdf_tables": "src/table/scan_pymupdf_tables.py",
}
# page_html (src/page_html.py) is a tool of its own: it is fast, so it runs inline instead of as a job

mcp = MCPServer("united-src")


# ---------- jobs ----------
def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _state(jid: str) -> dict | None:
    d = JOBS / jid
    if not (d / "job.json").exists():
        return None
    j = json.loads((d / "job.json").read_text())
    code = (d / "exit").read_text().strip() if (d / "exit").exists() else None
    j["status"] = "running" if code is None and _alive(j["pid"]) else ("done" if code == "0" else f"failed (exit {code})" if code else "stopped")
    return j


def _tail(path: Path, n: int) -> str:
    if not path.exists():
        return ""
    lines = path.read_text(errors="replace").replace("\r", "\n").splitlines()
    return "\n".join(lines[-n:])


def _start(script: str, args: list[str]) -> str:
    if script not in SCRIPTS:
        return f"unknown script '{script}'. Known: {', '.join(SCRIPTS)}"
    args = [str(a) for a in args]
    cmd = [PY, "-u", str(ROOT / SCRIPTS[script]), *args]
    jid = f"{time.strftime('%Y%m%d-%H%M%S')}-{script}"
    d = JOBS / jid
    d.mkdir(parents=True, exist_ok=True)
    wrapper = f'{" ".join(map(_q, cmd))} > {_q(str(d / "log"))} 2>&1; echo $? > {_q(str(d / "exit"))}'
    p = subprocess.Popen(["/bin/sh", "-c", wrapper], cwd=ROOT, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    (d / "job.json").write_text(json.dumps({"id": jid, "script": script, "args": args, "pid": p.pid, "started": time.time()}))
    return f"started job {jid}. Poll with job_status('{jid}')."


def _q(s: str) -> str:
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


def _engine(e: str) -> str | None:
    return None if e in ENGINES else f"engine must be one of {', '.join(ENGINES)}"


# ---------- generic job control ----------
@mcp.tool()
async def list_scripts() -> str:
    """The scripts under src/ that can be run as jobs, and the tool that wraps each."""
    return "\n".join(f"{k}: {v}" for k, v in SCRIPTS.items())


@mcp.tool()
async def job_status(job_id: str, tail_lines: int = 8) -> str:
    """Status of a background job (running / done / failed) with the last lines of its log."""
    j = _state(job_id)
    if not j:
        return f"no job '{job_id}'. See list_jobs."
    mins = (time.time() - j["started"]) / 60
    return f"{j['id']}: {j['status']} after {mins:.1f} min\n{_tail(JOBS / job_id / 'log', min(max(tail_lines, 1), 60))}"


@mcp.tool()
async def list_jobs(limit: int = 10) -> str:
    """The most recent background jobs and their status."""
    ids = sorted((p.name for p in JOBS.glob("*") if (p / "job.json").exists()), reverse=True)[: max(limit, 1)]
    return "\n".join(f"{i}: {_state(i)['status']}" for i in ids) or "no jobs yet"


@mcp.tool()
async def stop_job(job_id: str) -> str:
    """Stop a running background job (kills its whole process group)."""
    j = _state(job_id)
    if not j:
        return f"no job '{job_id}'"
    if j["status"] != "running":
        return f"{job_id} is not running ({j['status']})"
    try:
        os.killpg(os.getpgid(j["pid"]), signal.SIGTERM)
    except OSError as e:
        return f"could not stop: {e}"
    return f"stop signal sent to {job_id}"


# ---------- grouping (src/make_60_groups) ----------
@mcp.tool()
async def group_scan() -> str:
    """Start the feature scan of every PDF (writes similar_harness_features.json). Slow: runs as a background job."""
    return _start("group_scan", [])


@mcp.tool()
async def group_report() -> str:
    """Start the report step: ranks groups and writes similar_harness_spec.md. Needs group_scan to have run once."""
    return _start("group_report", [])


@mcp.tool()
async def group_summary() -> str:
    """Start the grouping summary: algorithm, group table, repeatability and folder checks."""
    return _start("group_summary", [])


# ---------- tables (src/table) ----------
@mcp.tool()
async def extract_tables(engine: str = "pymupdf", groups: str = "", limit: int = 0, workers: int = 0, force: bool = False,
                         layout_only: bool = False, no_postprocess: bool = False) -> str:
    """Start table extraction into table-extraction/<engine>/<group>/<pdf>/ as a background job. engine: pymupdf, docling, mineru (slow) or both (= pymupdf + docling).
    groups: comma-separated group NUMBERS, e.g. '01,02' (default 01-05); limit: only the first N PDFs;
    layout_only: Docling layout pass without the HTML/CSV export; force: redo PDFs that already have results. Resumable."""
    if err := _engine(engine):
        return err
    if groups and not re.fullmatch(r"\d{2}(\s*,\s*\d{2})*", groups):
        return "groups must be two-digit group numbers separated by commas, e.g. '01,02'"
    groups = groups.replace(" ", "")
    return _start("extract_tables", _flags(engine=engine, groups=groups, limit=limit, workers=workers, force=force,
                                           layout_only=layout_only, no_postprocess=no_postprocess))


@mcp.tool()
async def merge_tables(engine: str = "both", limit: int = 0) -> str:
    """Start the join of tables that continue across page breaks (writes merged/ folders and table-extraction/index.csv/json)."""
    if err := _engine(engine):
        return err
    return _start("merge_tables", _flags(engine=engine, limit=limit))


@mcp.tool()
async def compare_engines() -> str:
    """Start the PyMuPDF-vs-Docling comparison (writes table-extraction/comparison.md and comparison.csv)."""
    return _start("compare_engines", [])


@mcp.tool()
async def scan_pymupdf_tables() -> str:
    """Start the scan that lists which PDFs contain tables according to PyMuPDF. Slow: background job."""
    return _start("scan_pymupdf_tables", [])


@mcp.tool()
async def page_html(pdf: str, page: int, mode: str = "overlay") -> str:
    """Write one PDF page as a self-contained HTML file and return its path (a few ms to ~100 ms). pdf: path relative to the project
    root, e.g. pdfs/www.uhc.com/.../x.pdf. mode: overlay (image + invisible selectable text, looks identical), image, text
    (positioned text only), svg (vector), flow (semantic text, layout dropped)."""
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
    """Quick numbers from the files on disk (no job): PDFs and tables extracted per engine, merged tables, last index time."""
    lines = []
    for eng in ("pymupdf", "docling", "mineru"):
        metas = list((OUT / eng).glob("*/*/tables.json"))
        tables = sum(len(json.loads(m.read_text()).get("tables", [])) for m in metas)
        merged = len(list((OUT / eng).glob("*/*/merged/merged.json")))
        lines.append(f"{eng}: {len(metas)} PDFs, {tables} tables, {merged} PDFs with page-spanning tables")
    idx = OUT / "index.csv"
    lines.append(f"index.csv: {time.strftime('%Y-%m-%d %H:%M', time.localtime(idx.stat().st_mtime))}" if idx.exists() else "index.csv: not written yet")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
