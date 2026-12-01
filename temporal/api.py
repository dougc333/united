"""API + static server for the workflow dashboard: uvicorn api:app --app-dir temporal --port 8780
(serves ui/dist when built). Reads workflow status from the shared Temporal server; start/pause/resume go through it too."""
import socket
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from temporalio.api.enums.v1 import TaskQueueType
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest
from temporalio.client import Client, WorkflowExecutionStatus
from temporalio.service import RPCError

import categories as C
from workflows import AllCategoriesWorkflow, CategoryWorkflow, QCWorkflow

app = FastAPI()
_client: Client | None = None
KNOWN_QUEUES = [C.QUEUE, "united-group05", "sec-document-tools"]

SCHEMA = {
    "task_queue": C.QUEUE,
    "workflows": [
        {"name": "QCWorkflow", "id": "united-qc-<group folder>", "input": {"group": "str"}, "started_by": "CategoryWorkflow (child) or POST /api/categories/<group>/qc",
         "queries": {"state": "{group, phase, total, done}"}, "phases": ["starting", "per-document", "aggregating", "done"],
         "activities": ["qc_doc(group, rel) -> stem  (reuses out/temporal/<stem>.json; writes out/qc/<stem>.qc.json + .review.json)",
                        "qc_aggregate(group) -> qc summary  (processing-times.*, qc-result.json, src/review.html)"]},
        {"name": "CategoryWorkflow", "id": "united-<group folder>", "input": {"group": "str: group folder name"},
         "queries": {"state": "{group, phase, total, done, passed, failed, pages, failures[<=20], started_at}"},
         "signals": ["pause", "resume"], "phases": ["starting", "processing", "finalizing", "done"],
         "activities": ["list_files(group) -> [rel path]",
                        "process_pdf(group, rel) -> {stem, pages, ok, wall_s, error}  (30 min timeout, 2 attempts, 8 at once)",
                        "finalize(group) -> qc summary  (processing-times.*, qc-result.json, review.html)"],
         "returns": "final state + qc summary"},
        {"name": "AllCategoriesWorkflow", "id": "united-all", "input": {"groups": "list[str]"},
         "queries": {"state": "{group: 'running' | 'done passed/total'}"}, "signals": [],
         "activities": [], "children": "CategoryWorkflow, id united-<group>"},
    ],
}


async def client() -> Client:
    global _client
    if _client is None:
        _client = await Client.connect(C.ADDRESS)
    return _client


@app.get("/api/schema")
async def schema():
    return SCHEMA


@app.get("/api/queues")
async def queues():
    c, out = await client(), []
    for q in KNOWN_QUEUES:
        row = {"queue": q, "workflow_pollers": [], "activity_pollers": [], "backlog": 0}
        for kind, key in ((TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW, "workflow_pollers"), (TaskQueueType.TASK_QUEUE_TYPE_ACTIVITY, "activity_pollers")):
            r = await c.workflow_service.describe_task_queue(DescribeTaskQueueRequest(
                namespace="default", task_queue=TaskQueue(name=q), task_queue_type=kind, report_stats=True))
            row[key] = [p.identity for p in r.pollers]
            if r.HasField("task_queue_status"):
                row["backlog"] += r.task_queue_status.backlog_count_hint
        out.append(row)
    return out


@app.get("/api/workflows")
async def workflows(limit: int = 50):
    c, out = await client(), []
    async for w in c.list_workflows(limit=limit):
        out.append({"id": w.id, "type": w.workflow_type, "status": w.status.name if w.status else None,
                    "queue": w.task_queue, "start": w.start_time.isoformat(), "close": w.close_time.isoformat() if w.close_time else None})
    return out


async def live_state(wid: str):
    c = await client()
    h = c.get_workflow_handle(wid)
    try:
        d = await h.describe()
    except RPCError:
        return None, None
    status = d.status.name if d.status else None
    try:
        return status, await h.query("state")
    except Exception:  # noqa: BLE001 - closed/failed workflows may not answer queries
        try:
            return status, await h.result()
        except Exception:  # noqa: BLE001
            return status, None


def listening(port: int | None) -> bool:
    if not port:
        return False
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


@app.post("/api/categories/{group}/review")
async def start_review(group: str):
    """Start the group's own review server (serve_review.py: saves approvals/flags as JSON) if it is not running."""
    cat = next((c for c in C.categories() if c["id"] == group), None)
    if not cat or not cat["review_port"]:
        raise HTTPException(404, "no review server for this category")
    if not listening(cat["review_port"]):
        subprocess.Popen([sys.executable, "src/serve_review.py"], cwd=C.ROOT / group, start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"url": f"http://127.0.0.1:{cat['review_port']}/src/review.html"}


@app.get("/api/categories")
async def categories():
    out = []
    for cat in C.categories():
        status, state = await live_state(f"united-{cat['id']}")
        qc_status, qc_state = await live_state(f"united-qc-{cat['id']}")
        out.append({**cat, "workflow_status": status, "state": state, "qc": C.read_qc(cat["id"]), "qc_workflow": {"status": qc_status, "state": qc_state if isinstance(qc_state, dict) and "phase" in qc_state else None},
                    "review_url": f"http://127.0.0.1:{cat['review_port']}/src/review.html" if listening(cat["review_port"]) else None})
    return out


@app.post("/api/categories/{group}/start")
async def start(group: str):
    if group not in {c["id"] for c in C.categories()}:
        raise HTTPException(404, "unknown category")
    c = await client()
    try:
        await c.start_workflow(CategoryWorkflow.run, group, id=f"united-{group}", task_queue=C.QUEUE)
    except Exception as e:  # noqa: BLE001 - e.g. already running
        raise HTTPException(409, str(e)[:200])
    return {"started": f"united-{group}"}


@app.post("/api/categories/{group}/qc")
async def start_qc(group: str):
    """Run only the QC workflow (needs a previous category run: out/temporal/ results)."""
    if group not in {c["id"] for c in C.categories()}:
        raise HTTPException(404, "unknown category")
    try:
        await (await client()).start_workflow(QCWorkflow.run, group, id=f"united-qc-{group}", task_queue=C.QUEUE)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, str(e)[:200])
    return {"started": f"united-qc-{group}"}


@app.post("/api/start-all")
async def start_all():
    c = await client()
    groups = [x["id"] for x in C.categories()]
    await c.start_workflow(AllCategoriesWorkflow.run, groups, id="united-all", task_queue=C.QUEUE)
    return {"started": "united-all", "groups": groups}


@app.post("/api/categories/{group}/{action}")
async def signal(group: str, action: str):
    if action not in ("pause", "resume"):
        raise HTTPException(404)
    await (await client()).get_workflow_handle(f"united-{group}").signal(action)
    return {"ok": True}


ui = Path(__file__).parent / "ui" / "dist"
if ui.exists():
    app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
