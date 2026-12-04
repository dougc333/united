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

if __name__ == "__main__":
    mcp.run()
