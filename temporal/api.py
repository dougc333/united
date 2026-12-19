"""HTTP API + static UI server for the Temporal workflow monitor:
    bin/py -m uvicorn api:app --app-dir temporal --host 127.0.0.1 --port 8780
Serves /Users/dc/united/ui/dist when built.
"""
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from temporalio.api.enums.v1 import TaskQueueType
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest
from temporalio.client import Client
from temporalio.service import RPCError

ADDRESS = "127.0.0.1:7243"
KNOWN_QUEUES = [
    "united-dedup",
    "united-gpu",
    "united-html",
]

SCHEMA = {
    "address": ADDRESS,
    "task_queues": KNOWN_QUEUES,
    "workflows": [
        {"name": "DedupWorkflow", "queue": "united-dedup", "file": "temporal/dedup_workflow.py"},
        {"name": "RunPodJobWorkflow", "queue": "united-gpu", "file": "temporal/gpu_workflow.py"},
        {"name": "ColabJobWorkflow", "queue": "united-gpu", "file": "temporal/gpu_workflow.py"},
        {"name": "HtmlBackfillWorkflow", "queue": "united-html", "file": "temporal/html_workflow.py"},
    ],
}

app = FastAPI()
_client: Client | None = None


async def client() -> Client:
    global _client
    if _client is None:
        try:
            _client = await Client.connect(ADDRESS)
        except Exception as e:
            raise HTTPException(503, f"Temporal server unreachable at {ADDRESS}") from e
    return _client


@app.get("/api/schema")
async def schema():
    return SCHEMA


@app.get("/api/queues")
async def queues():
    c, out = await client(), []
    for q in KNOWN_QUEUES:
        row = {"queue": q, "workflow_pollers": [], "activity_pollers": [], "backlog": 0}
        for kind, key in (
            (TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW, "workflow_pollers"),
            (TaskQueueType.TASK_QUEUE_TYPE_ACTIVITY, "activity_pollers"),
        ):
            r = await c.workflow_service.describe_task_queue(
                DescribeTaskQueueRequest(
                    namespace="default",
                    task_queue=TaskQueue(name=q),
                    task_queue_type=kind,
                    report_stats=True,
                )
            )
            row[key] = [p.identity for p in r.pollers]
            if r.HasField("task_queue_status"):
                row["backlog"] += r.task_queue_status.backlog_count_hint
        out.append(row)
    return out


@app.get("/api/workflows")
async def workflows(limit: int = 50):
    c, out = await client(), []
    async for w in c.list_workflows(limit=limit):
        out.append(
            {
                "id": w.id,
                "type": w.workflow_type,
                "status": w.status.name if w.status else None,
                "queue": w.task_queue,
                "start": w.start_time.isoformat(),
                "close": w.close_time.isoformat() if w.close_time else None,
            }
        )
    return out


@app.post("/api/workflows/{wid}/terminate")
async def terminate_workflow(wid: str, body: dict = Body(default={})):
    """Terminate a running Temporal workflow immediately."""
    c = await client()
    reason = str(body.get("reason") or "terminated from UI")
    try:
        await c.get_workflow_handle(wid).terminate(reason=reason)
    except RPCError as e:
        raise HTTPException(404, str(e)[:200])
    return {"terminated": wid}


ui = Path(__file__).resolve().parents[1] / "ui" / "dist"
if ui.exists():
    app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
