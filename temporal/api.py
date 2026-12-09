"""API + static server for the workflow dashboard: uvicorn api:app --app-dir temporal --port 8780
(serves ui/dist when built). Reads workflow status from the shared Temporal server; start/pause/resume go through it too."""
import asyncio
import json
import re
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from temporalio.api.enums.v1 import TaskQueueType
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest
from temporalio.client import Client, WorkflowExecutionStatus
from temporalio.service import RPCError

import categories as C
from table_workflow import QUEUE as TABLE_QUEUE, BothScoreParams, BothScoreWorkflow, ChunkGateParams, ChunkGateWorkflow, TableExtractionWorkflow, TableParams, Tier1EvalParams, Tier1EvalWorkflow
from workflows import AllCategoriesWorkflow, CategoryWorkflow, QCWorkflow
from review_diagnostics import diagnose as diagnose_review_page

app = FastAPI()
_client: Client | None = None
KNOWN_QUEUES = [C.QUEUE, TABLE_QUEUE, "united-group05", "sec-document-tools"]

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


async def live_state(wid: str, temporal_client: Client | None = None):
    try:
        c = temporal_client or await client()
    except Exception:  # noqa: BLE001 - dashboard remains usable while Temporal is offline
        return None, None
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
        for _ in range(50):
            if listening(cat["review_port"]):
                break
            await asyncio.sleep(0.1)
        else:
            raise HTTPException(503, "review server failed to start")
    return {"url": f"http://127.0.0.1:{cat['review_port']}/src/review.html"}


@app.get("/api/categories")
async def categories():
    try:
        temporal_client = await client()
    except Exception:  # noqa: BLE001 - saved QC/review state does not require Temporal
        temporal_client = None
    out = []
    for cat in C.categories():
        if temporal_client is None:
            status, state = None, None
            qc_status, qc_state = None, None
        else:
            status, state = await live_state(f"united-{cat['id']}", temporal_client)
            qc_status, qc_state = await live_state(f"united-qc-{cat['id']}", temporal_client)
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


_TABLE_WORKER: subprocess.Popen | None = None


async def _ensure_table_worker(c: Client) -> None:
    """Start temporal/table_worker.py on demand if no worker is polling the united-tables queue."""
    global _TABLE_WORKER
    r = await c.workflow_service.describe_task_queue(
        DescribeTaskQueueRequest(
            namespace="default",
            task_queue=TaskQueue(name=TABLE_QUEUE),
            task_queue_type=TaskQueueType.TASK_QUEUE_TYPE_WORKFLOW,
        )
    )
    if r.pollers:
        return
    if _TABLE_WORKER is None or _TABLE_WORKER.poll() is not None:
        _TABLE_WORKER = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve().parent / "table_worker.py")],
            cwd=C.ROOT,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


@app.post("/api/extract-tables")
async def start_table_extraction(body: dict = Body(...)):
    """Start TableExtractionWorkflow on queue united-tables for the requested group numbers."""
    raw_groups = body.get("groups") or []
    if isinstance(raw_groups, str):
        raw_groups = [g.strip() for g in raw_groups.split(",") if g.strip()]
    groups = [str(g).strip().zfill(2) for g in raw_groups if re.fullmatch(r"\d{1,2}", str(g).strip())]
    if not groups:
        raise HTTPException(400, "Provide one or more group numbers (e.g. ['06', '07', ...])")
    engine = body.get("engine", "pymupdf")
    if engine not in ("pymupdf", "docling", "mineru", "both"):
        raise HTTPException(400, "engine must be pymupdf, docling, mineru, or both")
    force = bool(body.get("force", False))
    limit = int(body.get("limit") or 0)
    rsi_repair = bool(body.get("rsi_repair", False))
    max_usd = float(body.get("max_usd") or 5.0)
    model = str(body.get("model") or "fireworks:accounts/fireworks/models/deepseek-v4p1-flash")
    c = await client()
    await _ensure_table_worker(c)
    ts = datetime.now(timezone.utc).strftime("%H%M%S")
    wid = f"united-tables-{engine}-{'-'.join(groups)}-{ts}"
    await c.start_workflow(
        TableExtractionWorkflow.run,
        TableParams(groups=groups, engine=engine, limit=limit, force=force, join=True, rsi_repair=rsi_repair, max_usd=max_usd, model=model),
        id=wid,
        task_queue=TABLE_QUEUE,
    )
    return {"started": wid, "queue": TABLE_QUEUE, "groups": groups, "engine": engine, "rsi_repair": rsi_repair, "max_usd": max_usd}


@app.post("/api/score-both")
async def start_both_score(body: dict = Body(default={})):
    """Start BothScoreWorkflow: PyMuPDF + Docling on a random sample of non-duplicate PDFs, scored and gated for review."""
    raw = body.get("groups") or ["01", "02", "03"]
    if isinstance(raw, str):
        raw = [g.strip() for g in raw.split(",") if g.strip()]
    groups = [str(g).strip().zfill(2) for g in raw if re.fullmatch(r"\d{1,2}", str(g).strip())]
    if not groups:
        raise HTTPException(400, "Provide one or more group numbers")
    c = await client()
    await _ensure_table_worker(c)
    wid = f"united-both-score-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    await c.start_workflow(
        BothScoreWorkflow.run,
        BothScoreParams(groups=groups, sample=int(body.get("sample") or 100), seed=int(body.get("seed") or 7),
                        max_pages=int(body.get("max_pages") or 40), force=bool(body.get("force", False)), per_group=int(body.get("per_group") or 0), min_pages=int(body.get("min_pages") or 1)),
        id=wid, task_queue=TABLE_QUEUE)
    return {"started": wid, "queue": TABLE_QUEUE, "groups": groups}


@app.get("/api/extract-tables/{wid}")
async def table_extraction_state(wid: str):
    status, state = await live_state(wid)
    if status is None:
        raise HTTPException(404, "unknown workflow id")
    return {"id": wid, "status": status, "state": state}


@app.post("/api/chunk-gate")
async def start_chunk_gate(body: dict = Body(...)):
    """Start ChunkGateWorkflow on queue united-tables for group specs like '01-17', ['01','02'], or 'all'."""
    raw = body.get("groups")
    groups: list[str] = []
    if isinstance(raw, str) and raw.strip() and raw.strip().lower() != "all":
        for part in raw.split(","):
            part = part.strip()
            if "-" in part:
                a, b = part.split("-", 1)
                if a.strip().isdigit() and b.strip().isdigit():
                    groups.extend(f"{n:02d}" for n in range(int(a), int(b) + 1))
            elif part.isdigit():
                groups.append(f"{int(part):02d}")
    elif isinstance(raw, list):
        groups = [str(g).strip().zfill(2) for g in raw if re.fullmatch(r"\d{1,2}", str(g).strip())]
    max_rows = int(body.get("max_rows") or 25)
    c = await client()
    await _ensure_table_worker(c)
    ts = datetime.now(timezone.utc).strftime("%H%M%S")
    tag = f"{groups[0]}-{groups[-1]}" if len(groups) > 2 else ("-".join(groups) if groups else "all")
    wid = f"united-chunk-gate-{tag}-{ts}"
    await c.start_workflow(
        ChunkGateWorkflow.run,
        ChunkGateParams(groups=groups, max_rows=max_rows),
        id=wid,
        task_queue=TABLE_QUEUE,
    )
    return {"started": wid, "queue": TABLE_QUEUE, "groups": groups or "all", "max_rows": max_rows}


@app.get("/api/chunk-gate/{wid}")
async def chunk_gate_state(wid: str):
    status, state = await live_state(wid)
    if status is None:
        raise HTTPException(404, "unknown workflow id")
    return {"id": wid, "status": status, "state": state}


@app.post("/api/tier1-eval")
async def start_tier1_eval(body: dict = Body(default={})):
    """Start Tier1EvalWorkflow on queue united-tables across all 4,429 PDFs."""
    with_pymupdf = bool(body.get("with_pymupdf", True))
    c = await client()
    await _ensure_table_worker(c)
    ts = datetime.now(timezone.utc).strftime("%H%M%S")
    wid = f"united-tier1-eval-{ts}"
    await c.start_workflow(
        Tier1EvalWorkflow.run,
        Tier1EvalParams(with_pymupdf=with_pymupdf),
        id=wid,
        task_queue=TABLE_QUEUE,
    )
    return {"started": wid, "queue": TABLE_QUEUE, "with_pymupdf": with_pymupdf}


@app.get("/api/tier1-eval/{wid}")
async def tier1_eval_state(wid: str):
    status, state = await live_state(wid)
    if status is None:
        raise HTTPException(404, "unknown workflow id")
    return {"id": wid, "status": status, "state": state}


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


# ---------------------------------------------------------------- review (QC approval pages)
_ROWS: dict = {}


def _grp(group: str):
    if group not in {c["id"] for c in C.categories()}:
        raise HTTPException(404, "unknown category")
    qc, br, ht = C.load_group(group)
    if not qc.BASE_CACHE.exists():
        raise HTTPException(409, "no QC results yet: run the category workflow first")
    return qc, br, ht


def _doc(qc, stem: str) -> dict:
    base = json.loads(qc.BASE_CACHE.read_text())
    d = next((d for d in base["documents"] if d["document_id"] == stem), None)
    if not d:
        raise HTTPException(404, "unknown document")
    return d, base["harness"]


def _flags(qc, stem: str) -> list:
    return qc.load_flags(stem) if hasattr(qc, "load_flags") else []     # group 1's older qc.py has no flag support


def _page_size(ht, rows: dict, pno: int, row_cache: dict) -> tuple:
    r = rows.get(pno)
    if r and len(r) >= 5:
        return r[3], r[4]
    return 0, 0


_SIZES: dict = {}


def _pdf_sizes(ht, source: str) -> list:
    """Page sizes [(w, h)] in PDF points, for groups whose review rows do not carry them."""
    if source not in _SIZES:
        import pymupdf
        with pymupdf.open(ht.ROOT / source) as doc:
            _SIZES[source] = [(p.rect.width, p.rect.height) for p in doc]
    return _SIZES[source]


def _rows(ht, group: str, stem: str) -> dict:
    f = ht.OUT / "qc" / f"{stem}.review.json"
    key = (group, stem, f.stat().st_mtime)
    if key not in _ROWS:
        _ROWS.clear()
        _ROWS[key] = {r[0]: r for r in json.loads(f.read_text())["rows"]}
    return _ROWS[key]


@app.get("/api/review/{group}/docs")
async def review_docs(group: str):
    qc, br, ht = _grp(group)
    out = []
    for d in json.loads(qc.BASE_CACHE.read_text())["documents"]:
        a = qc.approval_summary(d, qc.load_approval(d["document_id"]))
        h = d["harness_result"]
        out.append({"id": d["document_id"], "pages": d["provenance"]["pages"], "harness": h["status"], "errors": len(h["errors"]),
                    "ocr_pages": len(d["ocr_pages"]), "approvable": a["approvable_pages"], "approved": a["approved_pages"],
                    "stale": len(a["stale_pages"]), "status": a["status"],
                    "open_flags": sum(not f["resolved"] for f in _flags(qc, d["document_id"]))})
    return out


def _review_documents(qc) -> tuple[list[dict], dict]:
    """Return the cached document records and harness provenance for bulk review operations."""
    base = json.loads(qc.BASE_CACHE.read_text())
    return base["documents"], base["harness"]


@app.post("/api/review/{group}/approve")
async def review_approve_group(group: str, body: dict = Body(...)):
    """Approve or unapprove every approvable page in a group."""
    qc, _, _ = _grp(group)
    documents, harness = _review_documents(qc)
    approve = bool(body.get("approve"))
    reviewer = body.get("reviewer") or None
    approved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for document in documents:
        if approve:
            pages = {
                str(page): {"hash": page_hash, "approved_at": approved_at, "reviewer": reviewer}
                for page, page_hash in document["page_hashes"].items()
                if page_hash
            }
        else:
            pages = {}
        qc.save_approval(document["document_id"], pages, document, harness)
    return {"summary": qc.refresh()["summary"]}


@app.get("/api/review/{group}/approvals/export")
async def review_export_approvals(group: str):
    """Export the legacy flat approval format, including stale approval hashes."""
    qc, _, _ = _grp(group)
    documents, _ = _review_documents(qc)
    approvals = []
    for document in documents:
        stem = document["document_id"]
        for page, approval in qc.load_approval(stem)["pages"].items():
            approvals.append({"pdf": stem, "page": int(page), **approval})
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "group": group,
        "approvals": approvals,
    }


@app.post("/api/review/{group}/approvals/import")
async def review_import_approvals(group: str, body: dict = Body(...)):
    """Import the legacy flat approval format without changing hashes, dates, or reviewers."""
    qc, _, _ = _grp(group)
    documents, harness = _review_documents(qc)
    by_id = {document["document_id"]: document for document in documents}
    imported: dict[str, dict] = {}
    for approval in body.get("approvals", []):
        stem = approval.get("pdf")
        page = approval.get("page")
        if stem not in by_id or not str(page).isdigit() or not isinstance(approval.get("hash"), str):
            continue
        imported.setdefault(stem, {})[str(int(page))] = {
            "hash": approval["hash"],
            "approved_at": approval.get("approved_at"),
            "reviewer": approval.get("reviewer"),
        }
    for stem, pages in imported.items():
        qc.save_approval(stem, pages, by_id[stem], harness)
    return {"documents_imported": len(imported), "summary": qc.refresh()["summary"]}


@app.get("/api/review/{group}/flags/export")
async def review_export_flags(group: str):
    """Export all group flags in the legacy flat format."""
    qc, _, _ = _grp(group)
    documents, _ = _review_documents(qc)
    flags = []
    for document in documents:
        stem = document["document_id"]
        flags.extend({"pdf": stem, **flag} for flag in _flags(qc, stem))
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "group": group,
        "flags": flags,
    }


@app.get("/api/review/{group}/docs/{stem}")
async def review_doc(group: str, stem: str):
    qc, br, ht = _grp(group)
    d, _ = _doc(qc, stem)
    appr = qc.load_approval(stem)["pages"]
    pages, rows = [], _rows(ht, group, stem)
    errs: dict = {}
    for e in d["harness_result"]["errors"]:
        m = re.match(r"p(\d+):", e)
        if m:
            errs.setdefault(int(m.group(1)), []).append(e)
    sizes = None
    for pno in range(1, d["provenance"]["pages"] + 1):
        h = d["page_hashes"].get(str(pno))
        a = appr.get(str(pno))
        pw, ph = _page_size(ht, rows, pno, {})
        if not pw:
            sizes = sizes or _pdf_sizes(ht, d["source"])
            pw, ph = sizes[pno - 1]
        pages.append({"page": pno, "hash": h, "pw": pw, "ph": ph, "errors": errs.get(pno, []), "ocr": h is None, "approved": bool(a and h and a["hash"] == h),
                      "stale": bool(a and h and a["hash"] != h), "approved_at": a and a.get("approved_at"), "reviewer": a and a.get("reviewer")})
    return {"id": stem, "source": d["source"], "harness_result": d["harness_result"], "pages": pages, "flags": _flags(qc, stem),
            "flags_supported": hasattr(qc, "save_flags")}


@app.get("/api/review/{group}/docs/{stem}/pages/{pno}/diagnose")
async def review_diagnose(group: str, stem: str, pno: int):
    """Return exact red-box targets for deterministic PDF/HTML fidelity errors."""
    qc, br, ht = _grp(group)
    d, _ = _doc(qc, stem)
    if d["page_hashes"].get(str(pno)) is None:
        return {"available": False}
    result = diagnose_review_page(ht, qc, stem, pno)
    # React's error painter consumes token indexes; retain a compact word list
    # so the existing viewer does not need category-specific knowledge.
    row = _rows(ht, group, stem).get(pno)
    result["html_words"] = ht.html_words(row[1])[:6000] if row else []
    result["missing"] = [m["text"] for m in result["pdf_marks"] if m["kind"] == "missing"]
    return result


@app.get("/api/review/{group}/docs/{stem}/pages/{pno}/image")
async def review_image(group: str, stem: str, pno: int):
    qc, br, ht = _grp(group)
    _doc(qc, stem)
    f = ht.OUT / "pages" / stem / f"page-{pno}.jpg"
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f, media_type="image/jpeg")


@app.get("/api/review/{group}/docs/{stem}/pages/{pno}/html", response_class=HTMLResponse)
async def review_html(group: str, stem: str, pno: int):
    """The extracted HTML for one page, as a standalone document (the React app shows it in an iframe)."""
    qc, br, ht = _grp(group)
    _doc(qc, stem)
    row = _rows(ht, group, stem).get(pno)
    if not row:
        raise HTTPException(404)
    css = br.CSS + ".fp{padding:12px}body{background:#fff}"
    return (f'<!doctype html><html><head><meta charset="utf-8"><base href="/api/review/{group}/assets/"><style>{css}</style></head>'
            f'<body><div class="fp">{row[1]}</div></body></html>')


@app.get("/api/review/{group}/assets/{path:path}")
async def review_asset(group: str, path: str):
    qc, br, ht = _grp(group)
    f = (ht.OUT / "html" / path).resolve()
    if (ht.OUT / "html").resolve() not in f.parents or not f.is_file():
        raise HTTPException(404)
    return FileResponse(f)


@app.post("/api/review/{group}/docs/{stem}/approve")
async def review_approve(group: str, stem: str, body: dict = Body(...)):
    """body: {pages: [int] | "all", approve: bool, reviewer: str}. Approval is bound to the page's current HTML hash."""
    qc, br, ht = _grp(group)
    d, harness = _doc(qc, stem)
    hashes = d["page_hashes"]
    want = [int(p) for p in hashes] if body.get("pages") == "all" else [int(p) for p in body.get("pages", [])]
    pages = dict(qc.load_approval(stem)["pages"])
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for p in want:
        if str(p) not in hashes:
            continue
        if body.get("approve"):
            pages[str(p)] = {"hash": hashes[str(p)], "approved_at": now, "reviewer": (body.get("reviewer") or None)}
        else:
            pages.pop(str(p), None)
    qc.save_approval(stem, pages, d, harness)
    return {"summary": qc.refresh()["summary"]}


@app.post("/api/review/{group}/docs/{stem}/flags")
async def review_flags(group: str, stem: str, body: dict = Body(...)):
    """body: {flags: [{id, page, bbox_pdf:[x0,y0,x1,y1] in PDF points (top-left origin), type, note, resolved, created_at,
    reviewer, html_hash}]}: the document's whole flag list, saved to flags/<stem>.flags.json like the old review page."""
    qc, br, ht = _grp(group)
    if not hasattr(qc, "save_flags"):
        raise HTTPException(501, "this group's qc.py predates flag support")
    d, harness = _doc(qc, stem)
    qc.save_flags(stem, body.get("flags", []), d, harness)
    return {"summary": qc.refresh()["summary"], "flags": _flags(qc, stem)}


ui = Path(__file__).parent / "ui" / "dist"
if ui.exists():
    app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
