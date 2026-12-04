"""MCP server (stdio) over the united Temporal workflows: start, poll and control one group's batch run.

Every tool returns a few lines, never PDF text, so the agent's context stays small. The work runs in the Temporal
worker (temporal/worker.py), not in this process, so it survives the agent session ending.

Run with:  bin/py temporal/mcp_server.py   (united/.venv-united, or $UNITED_PY)
Needs the dev server on 127.0.0.1:7243 and temporal/worker.py running; otherwise tools say how to start them.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp.server.mcpserver import MCPServer
from temporalio.client import Client, WorkflowExecutionStatus

import categories as C
from dedup_workflow import QUEUE as DEDUP_QUEUE, DedupParams, DedupWorkflow
from scan_workflow import QUEUE as SCAN_QUEUE, FeatureScanWorkflow, ScanParams
from table_workflow import QUEUE as TABLE_QUEUE, TableExtractionWorkflow, TableParams
from workflows import AllCategoriesWorkflow, CategoryWorkflow, QCWorkflow

mcp = MCPServer("united-batch")
_client: Client | None = None

DOWN = ("Temporal server not reachable at {a}. Start it: cd {r} && temporal server start-dev "
        "--ip 127.0.0.1 --port 7243 --ui-port 8243 --db-filename .temporal/temporal.db ; then the worker: "
        "{r}/bin/py temporal/worker.py".replace("{r}", str(Path(__file__).resolve().parent.parent)))


async def client() -> Client:
    global _client
    if _client is None:
        try:
            _client = await asyncio.wait_for(Client.connect(C.ADDRESS), 5)
        except Exception as e:  # noqa: BLE001 - refused, timeout, DNS...
            raise ConnectionError(str(e)) from e
    return _client


def known(group: str) -> str | None:
    ids = [c["id"] for c in C.categories()]
    return None if group in ids else f"Unknown group '{group}'. Known: {', '.join(ids)}"


async def status_of(wid: str) -> dict:
    """Status plus the workflow's `state` query; {} if the workflow does not exist."""
    h = (await client()).get_workflow_handle(wid)
    try:
        d = await h.describe()
    except Exception:  # noqa: BLE001 - not found
        return {}
    out = {"workflow_id": wid, "status": d.status.name if d.status else "UNKNOWN"}
    if d.status == WorkflowExecutionStatus.RUNNING:
        try:
            out["state"] = await h.query("state")
        except Exception as e:  # noqa: BLE001 - e.g. no worker polling
            out["state"] = f"query failed (is the worker running?): {str(e)[:120]}"
    return out


def brief(r: dict) -> str:
    if not r:
        return "not started"
    s = r.get("state")
    if isinstance(s, dict) and "phase" in s:
        line = f"{r['status']} phase={s['phase']} {s['done']}/{s['total']} passed={s['passed'] if 'passed' in s else '-'} " \
               f"failed={s.get('failed', '-')} pages={s.get('pages', '-')}"
        if s.get("failures"):
            line += "\nfailures: " + "; ".join(f"{f['stem']}: {f['error'][:80]}" for f in s["failures"][:5])
        return line
    return f"{r['status']} {s if s is not None else ''}".strip()


@mcp.tool()
async def list_groups() -> str:
    """List the document groups (group-NN-*) with PDF counts and the latest QC summary."""
    lines = []
    for c in C.categories():
        qc = C.read_qc(c["id"])
        lines.append(f"{c['id']}: {c['pdfs']} pdfs" + (f" | qc {qc}" if qc else ""))
    return "\n".join(lines) or "no groups found"


@mcp.tool()
async def start_group(group: str) -> str:
    """Start the batch run (process every PDF, then QC) for one group. Returns the workflow id, which is the handle."""
    if err := known(group):
        return err
    try:
        c = await client()
        await c.start_workflow(CategoryWorkflow.run, group, id=f"united-{group}", task_queue=C.QUEUE)
    except (asyncio.TimeoutError, ConnectionError):
        return DOWN.format(a=C.ADDRESS)
    except Exception as e:  # noqa: BLE001 - usually "already started"
        return f"not started: {str(e)[:200]}. Use check_group('{group}')."
    return f"started united-{group}. Poll with check_group('{group}') or wait_group('{group}')."


@mcp.tool()
async def start_all() -> str:
    """Start every group as child workflows of united-all. Heavy: only when the user asked for all groups."""
    try:
        groups = [c["id"] for c in C.categories()]
        await (await client()).start_workflow(AllCategoriesWorkflow.run, groups, id="united-all", task_queue=C.QUEUE)
    except (asyncio.TimeoutError, ConnectionError):
        return DOWN.format(a=C.ADDRESS)
    except Exception as e:  # noqa: BLE001
        return f"not started: {str(e)[:200]}"
    return f"started united-all with {len(groups)} groups"


@mcp.tool()
async def check_group(group: str) -> str:
    """Non-blocking status of a group's run: phase, done/total, passed/failed, first failures."""
    if err := known(group):
        return err
    try:
        return brief(await status_of(f"united-{group}"))
    except (asyncio.TimeoutError, ConnectionError):
        return DOWN.format(a=C.ADDRESS)


@mcp.tool()
async def wait_group(group: str, timeout_seconds: int = 60) -> str:
    """Block up to timeout_seconds (max 600) for the group's run to finish; returns the status either way."""
    if err := known(group):
        return err
    try:
        h = (await client()).get_workflow_handle(f"united-{group}")
        try:
            await asyncio.wait_for(h.result(), min(max(timeout_seconds, 1), 600))
        except (asyncio.TimeoutError, ConnectionError):
            pass
        except Exception as e:  # noqa: BLE001 - failed/cancelled workflow
            return f"workflow ended with error: {str(e)[:200]}"
        return brief(await status_of(f"united-{group}"))
    except (asyncio.TimeoutError, ConnectionError):
        return DOWN.format(a=C.ADDRESS)


@mcp.tool()
async def pause_group(group: str) -> str:
    """Pause a running group (in-flight PDFs finish, no new ones start)."""
    return await _signal(group, "pause")


@mcp.tool()
async def resume_group(group: str) -> str:
    """Resume a paused group."""
    return await _signal(group, "resume")


async def _signal(group: str, name: str) -> str:
    if err := known(group):
        return err
    try:
        await (await client()).get_workflow_handle(f"united-{group}").signal(name)
    except (asyncio.TimeoutError, ConnectionError):
        return DOWN.format(a=C.ADDRESS)
    except Exception as e:  # noqa: BLE001
        return f"{name} failed: {str(e)[:200]}"
    return f"{name} sent to united-{group}"


@mcp.tool()
async def start_qc(group: str) -> str:
    """Run only the QC step for a group (needs a previous run's results)."""
    if err := known(group):
        return err
    try:
        await (await client()).start_workflow(QCWorkflow.run, group, id=f"united-qc-{group}", task_queue=C.QUEUE)
    except (asyncio.TimeoutError, ConnectionError):
        return DOWN.format(a=C.ADDRESS)
    except Exception as e:  # noqa: BLE001
        return f"not started: {str(e)[:200]}"
    return f"started united-qc-{group}"


@mcp.tool()
async def get_qc_summary(group: str) -> str:
    """Latest QC summary for a group, read from its qc-result.json (no Temporal needed)."""
    if err := known(group):
        return err
    return str(C.read_qc(group) or "no qc-result.json yet")



# ---------- table extraction (temporal/table_workflow.py, task queue united-tables, worker: temporal/table_worker.py) ----------
TABLE_ENGINES = ("pymupdf", "docling", "mineru", "both")
TABLE_DOWN = DOWN + " ; and for tables: " + str(Path(__file__).resolve().parent.parent) + "/bin/py temporal/table_worker.py"


def table_id(engine: str, groups: list[str]) -> str:
    return f"united-tables-{engine}-{'-'.join(groups)}"


def parse_groups(groups: str) -> list[str] | None:
    g = [x.strip() for x in groups.split(",") if x.strip()]
    return g if g and all(x.isdigit() and len(x) == 2 for x in g) else None


def table_brief(r: dict) -> str:
    if not r:
        return "not started"
    s = r.get("state")
    if isinstance(s, dict):
        line = f"{r['status']} phase={s['phase']} engine={s['engine'] or '-'} {s['done']}/{s['total']} tables={s['tables']} " \
               f"errors={s['errors']} skipped={s['skipped']} failed={s['failed']}"
        if s.get("failures"):
            line += "\nfailures: " + "; ".join(f"{f['pdf']} ({f['engine']}): {f['error'][:80]}" for f in s["failures"][:5])
        return line
    return f"{r['status']} {s if s is not None else ''}".strip()


@mcp.tool()
async def start_tables(engine: str = "pymupdf", groups: str = "01,02,03,04,05", limit: int = 0, force: bool = False,
                       layout_only: bool = False) -> str:
    """Start the table-extraction workflow. engine: pymupdf, docling, mineru (slow) or both (= pymupdf then docling).
    groups: comma-separated two-digit group numbers, e.g. '01,02'. limit: only the first N PDFs (0 = all). force: redo finished PDFs.
    Returns the workflow id; poll with check_tables. Needs the dev server and temporal/table_worker.py."""
    g = parse_groups(groups)
    if engine not in TABLE_ENGINES or not g:
        return f"engine must be one of {', '.join(TABLE_ENGINES)}; groups like '01,02'"
    wid = table_id(engine, g)
    try:
        await (await client()).start_workflow(TableExtractionWorkflow.run, TableParams(groups=g, engine=engine, limit=limit, force=force,
                                              layout_only=layout_only), id=wid, task_queue=TABLE_QUEUE)
    except (asyncio.TimeoutError, ConnectionError):
        return TABLE_DOWN.format(a=C.ADDRESS)
    except Exception as e:  # noqa: BLE001 - usually "already started"
        return f"not started: {str(e)[:200]}. Use check_tables('{engine}', '{groups}')."
    return f"started {wid}. Poll with check_tables('{engine}', '{groups}')."


@mcp.tool()
async def check_tables(engine: str = "pymupdf", groups: str = "01,02,03,04,05") -> str:
    """Non-blocking status of a table-extraction run: phase, done/total, tables, errors, first failures."""
    g = parse_groups(groups)
    if not g:
        return "groups like '01,02'"
    try:
        wid = table_id(engine, g)
        r = await status_of(wid)
        if r.get("status") == "COMPLETED":   # the state query only works while running; a finished run's counts are its result
            try:
                r["state"] = await (await client()).get_workflow_handle(wid).result()
            except Exception as e:  # noqa: BLE001
                r["state"] = f"result unavailable: {str(e)[:120]}"
        return table_brief(r)
    except (asyncio.TimeoutError, ConnectionError):
        return TABLE_DOWN.format(a=C.ADDRESS)


@mcp.tool()
async def pause_tables(engine: str = "pymupdf", groups: str = "01,02,03,04,05") -> str:
    """Pause a table-extraction run between PDFs (running ones finish)."""
    return await _table_signal(engine, groups, "pause")


@mcp.tool()
async def resume_tables(engine: str = "pymupdf", groups: str = "01,02,03,04,05") -> str:
    """Resume a paused table-extraction run."""
    return await _table_signal(engine, groups, "resume")


async def _table_signal(engine: str, groups: str, name: str) -> str:
    g = parse_groups(groups)
    if not g:
        return "groups like '01,02'"
    try:
        await (await client()).get_workflow_handle(table_id(engine, g)).signal(name)
    except (asyncio.TimeoutError, ConnectionError):
        return TABLE_DOWN.format(a=C.ADDRESS)
    except Exception as e:  # noqa: BLE001
        return f"{name} failed: {str(e)[:200]}"
    return f"{name} sent to {table_id(engine, g)}"

# ---------- feature scan (temporal/scan_workflow.py, task queue united-scan, worker: temporal/scan_worker.py) ----------
SCAN_DOWN = DOWN + " ; and for the scan: " + str(Path(__file__).resolve().parent.parent) + "/bin/py temporal/scan_worker.py"


def scan_id(all_pages: bool, limit: int) -> str:
    return f"united-scan-{'all' if all_pages else 'sample'}" + (f"-limit{limit}" if limit else "")


def scan_brief(r: dict) -> str:
    if not r:
        return "not started"
    s = r.get("state")
    if isinstance(s, dict):
        line = f"{r['status']} phase={s['phase']} {s['done']}/{s['total']} pdfs_scanned={s['pdfs']} errors={s['errors']} " \
               f"retried={s['retried']} failed_chunks={s['failed']}"
        if s.get("result"):
            line += f" -> {s['result']['out']} ({s['result']['pdfs']} PDFs)"
        if s.get("failures"):
            line += "\nfailures: " + "; ".join(f"{f['chunk']}: {f['error'][:80]}" for f in s["failures"][:5])
        return line
    return f"{r['status']} {s if s is not None else ''}".strip()


@mcp.tool()
async def start_scan(all_pages: bool = False, limit: int = 0, force: bool = False, overwrite: bool = False, out: str = "") -> str:
    """Start the PDF feature scan (writes similar_harness_features.json). all_pages: every page (about 40 min) instead of 3 sampled pages
    (about 1 min). limit: only the first N PDFs (0 = all). force: scan chunks again even if their result file exists (default: resume).
    overwrite: let a 3-page run replace an all-pages file. out: another output path. Poll with check_scan. Needs the dev server and
    temporal/scan_worker.py."""
    wid = scan_id(all_pages, limit)
    try:
        await (await client()).start_workflow(FeatureScanWorkflow.run, ScanParams(all_pages=all_pages, limit=limit, force=force,
                                              overwrite=overwrite, out=out), id=wid, task_queue=SCAN_QUEUE)
    except (asyncio.TimeoutError, ConnectionError):
        return SCAN_DOWN.format(a=C.ADDRESS)
    except Exception as e:  # noqa: BLE001 - usually "already started"
        return f"not started: {str(e)[:200]}. Use check_scan({all_pages}, {limit})."
    return f"started {wid}. Poll with check_scan({all_pages}, {limit})."


@mcp.tool()
async def check_scan(all_pages: bool = False, limit: int = 0) -> str:
    """Non-blocking status of a feature-scan run: phase, chunks done/total, PDFs scanned, errors, output file when finished."""
    try:
        wid = scan_id(all_pages, limit)
        r = await status_of(wid)
        if r.get("status") == "COMPLETED":
            try:
                r["state"] = await (await client()).get_workflow_handle(wid).result()
            except Exception as e:  # noqa: BLE001
                r["state"] = f"result unavailable: {str(e)[:120]}"
        return scan_brief(r)
    except (asyncio.TimeoutError, ConnectionError):
        return SCAN_DOWN.format(a=C.ADDRESS)


@mcp.tool()
async def pause_scan(all_pages: bool = False, limit: int = 0) -> str:
    """Pause a scan run between chunks (running chunks finish)."""
    return await _scan_signal(all_pages, limit, "pause")


@mcp.tool()
async def resume_scan(all_pages: bool = False, limit: int = 0) -> str:
    """Resume a paused scan run."""
    return await _scan_signal(all_pages, limit, "resume")


async def _scan_signal(all_pages: bool, limit: int, name: str) -> str:
    try:
        await (await client()).get_workflow_handle(scan_id(all_pages, limit)).signal(name)
    except (asyncio.TimeoutError, ConnectionError):
        return SCAN_DOWN.format(a=C.ADDRESS)
    except Exception as e:  # noqa: BLE001
        return f"{name} failed: {str(e)[:200]}"
    return f"{name} sent to {scan_id(all_pages, limit)}"


# ---------- duplicate detection (temporal/dedup_workflow.py, task queue united-dedup, worker: temporal/dedup_worker.py) ----------
DEDUP_DOWN = DOWN + " ; and for duplicates: " + str(Path(__file__).resolve().parent.parent) + "/bin/py temporal/dedup_worker.py"


def dedup_id(groups: list[str], limit: int) -> str:
    return "united-dedup-" + ("-".join(groups) if groups else "all") + (f"-limit{limit}" if limit else "")


def dedup_brief(r: dict) -> str:
    if not r:
        return "not started"
    s = r.get("state")
    if isinstance(s, dict):
        res = s["results"].values()
        line = (f"{r['status']} phase={s['phase']} groups {s['groups_done']}/{s['groups_total']} chunks {s['chunks_done']}/{s['chunks_total']} "
                f"pdfs={s['pdfs']} duplicate_groups={sum(x['duplicate_groups'] for x in res)} "
                f"removable={sum(x['duplicates_removable'] for x in res)} failed_chunks={s['failed']}")
        if s.get("all"):
            line += f"\nacross groups: {s['all']['duplicate_groups']} duplicate groups, {s['all']['duplicates_removable']} removable"
        if s.get("failures"):
            line += "\nfailures: " + "; ".join(f"{f['group']}/{f['chunk']}: {f['error'][:80]}" for f in s["failures"][:5])
        return line
    return f"{r['status']} {s if s is not None else ''}".strip()


@mcp.tool()
async def start_dedup(groups: str = "", limit: int = 0, force: bool = False, across_groups: bool = False, out: str = "") -> str:
    """Start the duplicate-PDF detection (same tables or same shingle hash) inside each group. Writes dedup/<group-folder>.json per group.
    groups: comma-separated two-digit group numbers, e.g. '21,30' (empty = every group). limit: only the first N PDFs of each group.
    force: fingerprint chunks again (default: resume). across_groups: also compare PDFs between groups (dedup/_all.json). out: another
    output folder. Poll with check_dedup. Needs the dev server and temporal/dedup_worker.py."""
    g = parse_groups(groups) if groups else []
    if g is None:
        return "groups like '21,30' (or empty for all)"
    wid = dedup_id(g, limit)
    try:
        await (await client()).start_workflow(DedupWorkflow.run, DedupParams(groups=g, limit=limit, force=force, across_groups=across_groups,
                                              out=out), id=wid, task_queue=DEDUP_QUEUE)
    except (asyncio.TimeoutError, ConnectionError):
        return DEDUP_DOWN.format(a=C.ADDRESS)
    except Exception as e:  # noqa: BLE001 - usually "already started"
        return f"not started: {str(e)[:200]}. Use check_dedup('{groups}', {limit})."
    return f"started {wid}. Poll with check_dedup('{groups}', {limit})."


@mcp.tool()
async def check_dedup(groups: str = "", limit: int = 0) -> str:
    """Non-blocking status of a duplicate-detection run: phase, groups and chunks done, duplicate groups found, removable PDFs."""
    g = parse_groups(groups) if groups else []
    if g is None:
        return "groups like '21,30' (or empty for all)"
    try:
        wid = dedup_id(g, limit)
        r = await status_of(wid)
        if r.get("status") == "COMPLETED":
            try:
                r["state"] = await (await client()).get_workflow_handle(wid).result()
            except Exception as e:  # noqa: BLE001
                r["state"] = f"result unavailable: {str(e)[:120]}"
        return dedup_brief(r)
    except (asyncio.TimeoutError, ConnectionError):
        return DEDUP_DOWN.format(a=C.ADDRESS)


@mcp.tool()
async def pause_dedup(groups: str = "", limit: int = 0) -> str:
    """Pause a duplicate-detection run between chunks (running chunks finish)."""
    return await _dedup_signal(groups, limit, "pause")


@mcp.tool()
async def resume_dedup(groups: str = "", limit: int = 0) -> str:
    """Resume a paused duplicate-detection run."""
    return await _dedup_signal(groups, limit, "resume")


async def _dedup_signal(groups: str, limit: int, name: str) -> str:
    g = parse_groups(groups) if groups else []
    if g is None:
        return "groups like '21,30' (or empty for all)"
    try:
        await (await client()).get_workflow_handle(dedup_id(g, limit)).signal(name)
    except (asyncio.TimeoutError, ConnectionError):
        return DEDUP_DOWN.format(a=C.ADDRESS)
    except Exception as e:  # noqa: BLE001
        return f"{name} failed: {str(e)[:200]}"
    return f"{name} sent to {dedup_id(g, limit)}"


if __name__ == "__main__":
    mcp.run()
