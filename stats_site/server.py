"""Stats site of the project.   /Users/dc/united/bin/py /Users/dc/united/stats_site/server.py   then open http://127.0.0.1:8545

Only this Mac can open it. The numbers come from data/stats.json, which the Temporal workflow `united_stats` (flow.py) writes.
The worker for that workflow runs inside this program. No model and no paid service."""
import asyncio, html, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import uvicorn  # noqa: E402
from fastapi import Body, FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse  # noqa: E402
from temporalio.api.enums.v1 import TaskQueueType  # noqa: E402
from temporalio.api.taskqueue.v1 import TaskQueue  # noqa: E402
from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest  # noqa: E402
from temporalio.client import Client  # noqa: E402
from temporalio.common import WorkflowIDConflictPolicy  # noqa: E402
from temporalio.exceptions import WorkflowAlreadyStartedError  # noqa: E402
from temporalio.worker import Worker  # noqa: E402

import compute, flow  # noqa: E402,E401

PORT = int(os.environ.get("PORT", 8545)); TEMPORAL = os.environ.get("TEMPORAL", "127.0.0.1:7243"); WEB = "http://127.0.0.1:8243"
OWN = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
LIVE = {"client": None, "worker": False, "why": "connecting", "scan": None}


async def work():
    """Keep a worker connected. Temporal may be started after this site."""
    while True:
        try:
            LIVE["client"] = c = await Client.connect(TEMPORAL)
            with ThreadPoolExecutor(4) as pool:
                async with Worker(c, task_queue=flow.QUEUE, workflows=[flow.StatsFlow], activities=flow.ACTIVITIES, activity_executor=pool, max_heartbeat_throttle_interval=timedelta(seconds=3)):
                    LIVE.update(worker=True, why="")
                    while True:   # the worker connects again by itself, so a missed answer must not stop it and the job it runs
                        await asyncio.sleep(5)
                        try: await c.service_client.check_health(timeout=timedelta(seconds=10)); LIVE.update(worker=True, why="")
                        except Exception: LIVE.update(worker=False, why=f"Temporal does not answer at {TEMPORAL}")
        except asyncio.CancelledError: raise
        except Exception as e: LIVE.update(client=None, worker=False, why=f"Temporal does not answer at {TEMPORAL}"); print("temporal:", str(e)[:150], flush=True)
        await asyncio.sleep(4)


@asynccontextmanager
async def life(_):
    task = asyncio.create_task(work())
    try: yield
    finally: flow.kill_all(); task.cancel(); await asyncio.gather(task, return_exceptions=True)


app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def local_only(request: Request, go):
    # Another web page in the browser must not be able to start work here: its Origin differs.
    if request.headers.get("host") not in OWN or (request.method != "GET" and request.headers.get("origin") not in {"http://" + h for h in OWN}): return JSONResponse({"detail": "local only"}, 403)
    r = await go(request); r.headers["Cache-Control"] = "no-store"; r.headers["X-Frame-Options"] = "DENY"; return r


def client():
    if not LIVE["client"] or not LIVE["worker"]: raise HTTPException(503, "Temporal isn't running. Start it from the start page (http://127.0.0.1:8540) and wait a few seconds.")
    return LIVE["client"]


async def listening(c, queue):
    r = await c.workflow_service.describe_task_queue(DescribeTaskQueueRequest(namespace="default", task_queue=TaskQueue(name=queue), task_queue_type=TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW))
    return any(p.last_access_time.seconds > time.time() - 90 for p in r.pollers)


@app.get("/")
def page(): return FileResponse(HERE / "index.html", media_type="text/html")


@app.get("/img/{name}")
def picture(name: str):
    f = HERE / "img" / name
    if not re.fullmatch(r"[a-z0-9-]+\.(jpg|gif)", name) or not f.is_file(): raise HTTPException(404, "No such picture.")
    return FileResponse(f)


# Folders whose code and spec files the site may show. Nothing else on this Mac can be opened through it.
SHOWN = ("table_harness", "dataflywheel/specs", "providers", "drug_lists", "tables_vs_figures", "stats_site", "src/dedup/router.py")
HIDDEN = re.compile(r"(^|/)(\.|__pycache__|runs|out|data|img|score)|models\.json|(key|secret|token|credential)", re.I)


@app.get("/code/{path:path}")
def code(path: str):
    f = (compute.ROOT / path).resolve(); root = compute.ROOT.resolve()
    if not f.is_relative_to(root): raise HTTPException(404, "Not shown here.")
    rel = f.relative_to(root).as_posix()
    if not any(rel == s or rel.startswith(s + "/") for s in SHOWN) or HIDDEN.search(rel) or not f.exists() or (f.is_file() and f.suffix not in (".py", ".json", ".md", ".html", ".sh")): raise HTTPException(404, "Not shown here.")
    up = "/".join(rel.split("/")[:-1]); up = up if any(up == s or up.startswith(s + "/") for s in SHOWN) else ""
    if f.is_dir():
        items = sorted((p for p in f.iterdir() if not HIDDEN.search(p.relative_to(root).as_posix()) and (p.is_dir() or p.suffix in (".py", ".json", ".md"))), key=lambda p: (p.is_file(), p.name))
        body = "<ul>" + "".join(f'<li><a href="/code/{html.escape(p.relative_to(root).as_posix())}">{html.escape(p.name)}{"/" if p.is_dir() else ""}</a></li>' for p in items) + "</ul>"
    else:
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        body = "<pre>" + "\n".join(f'<i>{n:>5}</i>  {html.escape(l)}' for n, l in enumerate(lines[:6000], 1)) + "</pre>"
    return HTMLResponse(f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{html.escape(rel)}</title>
<style>:root{{color-scheme:light dark}}body{{margin:20px;font:15px/1.5 system-ui,sans-serif;background:light-dark(#fff,#191919);color:light-dark(#191919,#efefef)}}a{{color:light-dark(#2457a8,#8db3f3)}}pre{{font:13px/1.5 ui-monospace,monospace;overflow-x:auto}}i{{font-style:normal;color:light-dark(#8a8a8a,#777);user-select:none}}</style>
<p><a href="/">United stats</a>{f' / <a href="/code/{html.escape(up)}">{html.escape(up)}</a>' if up else ''} / <b>{html.escape(rel.split("/")[-1])}</b></p>{body}""", headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


@app.get("/api/stats")
def stats(): return {"stats": compute.load(), "names": compute.NAMES, "defaults": compute.PLAN, "routes": compute.ROUTES}


@app.get("/api/plan")
def plan(): return json.loads((HERE / "plan.json").read_text(encoding="utf-8"))


@app.get("/api/temporal")
async def temporal():
    out = {"up": LIVE["worker"], "why": LIVE["why"], "web": WEB, "scan_worker": False, "runs": [], "progress": dict(flow.PROGRESS)}
    if not out["up"]: return out
    c = LIVE["client"]
    try:
        out["scan_worker"] = await listening(c, flow.SCAN_QUEUE)
        async for w in c.list_workflows(f"WorkflowType IN ('{flow.NAME}', '{flow.SCAN}')", limit=8):
            r = {"id": w.id, "run": w.run_id, "type": w.workflow_type, "status": w.status.name if w.status else "", "start": w.start_time.isoformat(), "end": w.close_time.isoformat() if w.close_time else None}
            if r["status"] == "RUNNING":
                try: r["state"] = await asyncio.wait_for(c.get_workflow_handle(w.id, run_id=w.run_id).query("state"), 3)
                except Exception: pass
            out["runs"].append(r)
    except Exception as e: out["why"] = str(e)[:200]
    return out


@app.post("/api/run")
async def run(body: dict = Body(default={})):
    jobs = [j for j in body.get("jobs") or [] if j in flow.JOBS]
    parts = [p for j in jobs for p in flow.JOBS[j][1]] or [p for p in body.get("parts") or list(compute.SECTIONS) if p in compute.SECTIONS]
    if not parts: raise HTTPException(400, "Unknown part.")
    c = client(); scan = bool(body.get("scan"))
    if scan and not await listening(c, flow.SCAN_QUEUE): raise HTTPException(409, "The scan worker isn't running. Press “Start scan worker” first.")
    try: compute.schedule(body.get("plan") or {}) if body.get("plan") else None
    except (TypeError, ValueError): raise HTTPException(400, "The workers, part size and seconds must be numbers.")
    try: h = await c.start_workflow(flow.NAME, flow.Params(parts, body.get("plan") or {}, scan, jobs), id="united-stats", task_queue=flow.QUEUE, id_conflict_policy=WorkflowIDConflictPolicy.FAIL)
    except WorkflowAlreadyStartedError: raise HTTPException(409, "A calculation is already running.")
    return {"id": h.id, "run": h.first_execution_run_id}


@app.post("/api/stop")
async def stop():
    """Stop the run. Pages that were labelled stay, so the next run goes on from there."""
    try: await client().get_workflow_handle("united-stats").cancel(); flow.kill_all()   # at once, or the next run could write the same pages twice
    except HTTPException: raise
    except Exception: raise HTTPException(409, "Nothing is running.")
    return {}


@app.post("/api/scan-worker")
async def scan_worker():
    """Your own worker for step1_united. It keeps running until this Mac stops it."""
    if await listening(client(), flow.SCAN_QUEUE) or (LIVE["scan"] and LIVE["scan"].poll() is None): raise HTTPException(409, "The scan worker is already running.")
    compute.OUT.mkdir(exist_ok=True)
    with open(compute.OUT / "scan-worker.log", "ab") as log: LIVE["scan"] = subprocess.Popen([str(compute.ROOT / "bin/py"), str(compute.ROOT / "temporal/step1_united_worker.py")], cwd=compute.ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    return {"pid": LIVE["scan"].pid}


if __name__ == "__main__":
    print(f"Stats: http://127.0.0.1:{PORT}   (Ctrl+C stops it)", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
