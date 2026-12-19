"""HTTP API + static UI server for the Temporal workflow monitor & Duplicate Validator:
    bin/py -m uvicorn api:app --app-dir temporal --host 127.0.0.1 --port 8780
Serves /Users/dc/united/ui/dist when built.
"""
import asyncio
import csv
import difflib
import json
import os
import random
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from temporalio.api.enums.v1 import TaskQueueType
from temporalio.api.taskqueue.v1 import TaskQueue
from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest
from temporalio.client import Client
from temporalio.service import RPCError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src" / "dedup") not in sys.path:
    sys.path.insert(0, str(ROOT / "src" / "dedup"))
PDFS_ROOT = (ROOT / "pdfs").resolve()
DEDUP_ALL = ROOT / "dedup" / "_all.json"
DEDUP_REVIEWS = ROOT / "dedup" / "reviews.json"
EXACT_PAGE_REVIEWS = ROOT / "dedup" / "exact_page_reviews.json"
PAGE_DEDUP_DB = ROOT / "dedup" / "page_dedup.db"
PAGE_DEDUP_SUMMARY = ROOT / "dedup" / "page_dedup_summary.json"
MANIFEST_CSV = ROOT / "manifest.csv"
_compare_cache: dict[tuple[str, str], dict] = {}
_manifest_cache: tuple[float, dict[str, str]] | None = None


def _load_manifest_urls() -> dict[str, str]:
    global _manifest_cache
    if not MANIFEST_CSV.is_file():
        return {}
    mtime = MANIFEST_CSV.stat().st_mtime
    if _manifest_cache and _manifest_cache[0] == mtime:
        return _manifest_cache[1]
    urls: dict[str, str] = {}
    root_prefix = str(ROOT) + "/"
    with MANIFEST_CSV.open("r", encoding="utf-8", errors="ignore", newline="") as fh:
        for row in csv.DictReader(fh):
            raw_path = (row.get("path") or "").strip()
            url = (row.get("url") or "").strip()
            if not raw_path or not url:
                continue
            rel = raw_path[len(root_prefix):] if raw_path.startswith(root_prefix) else raw_path
            urls[rel] = url
    _manifest_cache = (mtime, urls)
    return urls


def _crawl_url_for(rel_path: str, urls: dict[str, str]) -> str:
    if rel_path in urls:
        return urls[rel_path]
    if rel_path.startswith("pdfs/"):
        return "https://" + rel_path[len("pdfs/"):]
    return rel_path

ADDRESS = "127.0.0.1:7243"
KNOWN_QUEUES = [
    "united-dedup",
    "united-step1",
    "united-gpu",
    "united-html",
]

SCHEMA = {
    "address": ADDRESS,
    "task_queues": KNOWN_QUEUES,
    "workflows": [
        {"name": "DedupWorkflow", "queue": "united-dedup", "file": "temporal/dedup_workflow.py"},
        {"name": "PageDedupWorkflow", "queue": "united-dedup", "file": "temporal/dedup_workflow.py"},
        {"name": "step1_united", "queue": "united-step1", "file": "temporal/step1_united_workflow.py"},
        {"name": "RunPodJobWorkflow", "queue": "united-gpu", "file": "temporal/gpu_workflow.py"},
        {"name": "HtmlBackfillWorkflow", "queue": "united-html", "file": "temporal/html_workflow.py"},
    ],
}

app = FastAPI()
_client: Client | None = None
_dup_cache: tuple[float, dict] | None = None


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


@app.get("/api/workflows/{wid}/state")
async def workflow_state(wid: str):
    """Query live workflow state (e.g., step1_united or PageDedupWorkflow)."""
    c = await client()
    try:
        st = await c.get_workflow_handle(wid).query("state")
        return st
    except RPCError as e:
        raise HTTPException(404, str(e)[:200])


@app.post("/api/workflows/step1_united/start")
async def start_step1_united(body: dict = Body(default={})):
    """Start repeatable step1_united workflow on queue united-step1."""
    from step1_united_workflow import QUEUE as STEP1_QUEUE, WORKFLOW_NAME, Step1UnitedParams

    c = await client()
    limit = int(body.get("limit") or 0)
    per_chunk = int(body.get("per_chunk") or 30)
    force = bool(body.get("force") or False)
    wid = f"{WORKFLOW_NAME}-{int(datetime.now(timezone.utc).timestamp())}"
    handle = await c.start_workflow(
        WORKFLOW_NAME,
        Step1UnitedParams(limit=limit, per_chunk=per_chunk, force=force),
        id=wid,
        task_queue=STEP1_QUEUE,
    )
    return {"id": handle.id, "queue": STEP1_QUEUE, "workflow": WORKFLOW_NAME}


@app.get("/api/step1-united/summary")
async def step1_united_summary():
    """Return latest step1_united summary JSON if available."""
    summary_file = ROOT / "rsi" / "data" / "step1_united_summary.json"
    if not summary_file.is_file():
        return {"available": False}
    try:
        data = json.loads(summary_file.read_text(encoding="utf-8"))
        return {"available": True, **data}
    except Exception as e:
        raise HTTPException(500, f"Failed reading step1_united_summary.json: {e}")


# ------------------------------------------------------------------ duplicate validator


def _load_page_counts() -> dict[str, int]:
    if not PAGE_DEDUP_DB.is_file():
        return {}
    conn = sqlite3.connect(str(PAGE_DEDUP_DB))
    try:
        return dict(conn.execute("SELECT rel_path, page_count FROM documents").fetchall())
    finally:
        conn.close()


def _load_duplicates() -> dict:
    global _dup_cache
    if not DEDUP_ALL.is_file():
        raise HTTPException(404, "dedup/_all.json not found")
    mtime = DEDUP_ALL.stat().st_mtime
    db_mtime = PAGE_DEDUP_DB.stat().st_mtime if PAGE_DEDUP_DB.is_file() else 0.0
    cache_key = mtime + db_mtime
    if _dup_cache and _dup_cache[0] == cache_key:
        return _dup_cache[1]
    page_counts = _load_page_counts()
    manifest_urls = _load_manifest_urls()
    raw = json.loads(DEDUP_ALL.read_text(encoding="utf-8"))
    groups = []
    for idx, g in enumerate(raw.get("groups", []), 1):
        canon = g["canonical"]
        members = []
        for m in g.get("members", []):
            rel = m["path"]
            fp = ROOT / rel
            exists = fp.is_file()
            size_bytes = fp.stat().st_size if exists else 0
            p = Path(rel)
            members.append(
                {
                    "path": rel,
                    "name": p.name,
                    "dir": str(p.parent),
                    "crawl_url": _crawl_url_for(rel, manifest_urls),
                    "signals": m.get("signals", []),
                    "is_canonical": rel == canon,
                    "size_bytes": size_bytes,
                    "page_count": page_counts.get(rel, 0),
                    "exists": exists,
                }
            )
        # Keep canonical first so Left pane starts on canonical and Right pane starts on next doc
        members.sort(key=lambda item: (0 if item["is_canonical"] else 1, item["path"]))
        groups.append(
            {
                "id": idx,
                "canonical": canon,
                "name": Path(canon).name,
                "signals": g.get("signals", []),
                "size": len(members),
                "members": members,
            }
        )
    payload = {
        "total_groups": len(groups),
        "total_pdfs": sum(g["size"] for g in groups),
        "removable": sum(max(g["size"] - 1, 0) for g in groups),
        "by_signal": raw.get("by_signal", {}),
        "groups": groups,
    }
    _dup_cache = (cache_key, payload)
    return payload


def _read_reviews() -> dict:
    if not DEDUP_REVIEWS.is_file():
        return {}
    try:
        return json.loads(DEDUP_REVIEWS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_reviews(reviews: dict) -> None:
    DEDUP_REVIEWS.parent.mkdir(parents=True, exist_ok=True)
    tmp = DEDUP_REVIEWS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(reviews, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, DEDUP_REVIEWS)


@app.get("/api/duplicates")
async def get_duplicates():
    data = _load_duplicates()
    return {**data, "reviews": _read_reviews()}


@app.post("/api/duplicates/review")
async def save_duplicate_review(body: dict = Body(...)):
    canonical = str(body.get("canonical") or "").strip()
    status = str(body.get("status") or "").strip()
    note = str(body.get("note") or "").strip()
    if not canonical:
        raise HTTPException(400, "canonical is required")
    if status not in ("", "confirmed", "not_duplicate", "partial"):
        raise HTTPException(400, "invalid status")
    reviews = _read_reviews()
    if not status and not note:
        reviews.pop(canonical, None)
        entry = None
    else:
        entry = {
            "status": status,
            "note": note,
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        reviews[canonical] = entry
    _write_reviews(reviews)
    return {"ok": True, "canonical": canonical, "review": entry}


def _resolve_pdf(rel: str) -> Path:
    target = (ROOT / rel).resolve()
    if PDFS_ROOT not in target.parents or target.suffix.lower() != ".pdf" or not target.is_file():
        raise HTTPException(404, "PDF not found")
    return target


@app.get("/api/duplicates/compare")
async def compare_duplicates(left: str = Query(...), right: str = Query(...)):
    _resolve_pdf(left)
    _resolve_pdf(right)
    key = (left, right)
    if key in _compare_cache:
        return _compare_cache[key]
    import page_dedup

    result = await asyncio.to_thread(page_dedup.compare_two_pdfs, left, right)
    if len(_compare_cache) >= 500:
        _compare_cache.clear()
    _compare_cache[key] = result
    return result


def _render_highlighted_page_pdf(this_path: Path, other_path: Path, page_num: int, other_page_num: int) -> bytes:
    """Return a single-page PDF of this_path[page_num] with words differing from other_path[other_page_num] highlighted in yellow."""
    import pymupdf

    def _norm_tok(word: str) -> str:
        t = re.sub(r"[^a-z0-9]+", "", word.lower())
        return t if t else word.lower()

    with pymupdf.open(this_path) as doc_a:
        if not len(doc_a):
            raise HTTPException(404, "Empty PDF")
        idx_a = max(0, min(page_num - 1, len(doc_a) - 1))
        page_a = doc_a[idx_a]
        words_a = page_a.get_text("words")

        words_b = []
        if other_path.is_file():
            with pymupdf.open(other_path) as doc_b:
                if 0 <= other_page_num - 1 < len(doc_b):
                    words_b = doc_b[other_page_num - 1].get_text("words")

        ta = [_norm_tok(w[4]) for w in words_a]
        tb = [_norm_tok(w[4]) for w in words_b]
        sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
        diff_rects: list[pymupdf.Rect] = []
        for tag, i1, i2, _, _ in sm.get_opcodes():
            if tag != "equal":
                for i in range(i1, i2):
                    w = words_a[i]
                    diff_rects.append(pymupdf.Rect(w[0] - 1.0, w[1] - 0.8, w[2] + 1.0, w[3] + 0.8))

        # Merge contiguous word boxes on the same line into clean yellow highlight bars
        merged: list[pymupdf.Rect] = []
        for r in diff_rects:
            if (
                merged
                and abs(r.y0 - merged[-1].y0) <= 3.5
                and abs(r.y1 - merged[-1].y1) <= 3.5
                and r.x0 - merged[-1].x1 <= 10.0
                and r.x0 >= merged[-1].x0 - 2.0
            ):
                merged[-1] = merged[-1] | r
            else:
                merged.append(r)

        out = pymupdf.open()
        out.insert_pdf(doc_a, from_page=idx_a, to_page=idx_a)
        out_page = out[0]
        if merged:
            shape = out_page.new_shape()
            for r in merged:
                shape.draw_rect(r)
            shape.finish(color=(0.88, 0.65, 0.0), width=0.6, fill=(1.0, 0.93, 0.15), fill_opacity=0.45)
            shape.commit(overlay=True)
        return out.tobytes()


def _render_page_png(
    this_path: Path,
    page_num: int,
    other_path: Path | None,
    other_page_num: int,
    highlight: bool,
    dpi: int,
) -> bytes:
    """Render one PDF page to PNG, optionally with yellow word-level diff boxes against other_path[other_page_num]."""
    import pymupdf

    def _norm_tok(word: str) -> str:
        t = re.sub(r"[^a-z0-9]+", "", word.lower())
        return t if t else word.lower()

    with pymupdf.open(this_path) as doc_a:
        if not len(doc_a):
            raise HTTPException(404, "Empty PDF")
        idx_a = max(0, min(page_num - 1, len(doc_a) - 1))
        page_a = doc_a[idx_a]

        if highlight and other_path and other_path.is_file():
            words_a = page_a.get_text("words")
            words_b = []
            with pymupdf.open(other_path) as doc_b:
                if 0 <= other_page_num - 1 < len(doc_b):
                    words_b = doc_b[other_page_num - 1].get_text("words")
            ta = [_norm_tok(w[4]) for w in words_a]
            tb = [_norm_tok(w[4]) for w in words_b]
            sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
            diff_rects: list[pymupdf.Rect] = []
            for tag, i1, i2, _, _ in sm.get_opcodes():
                if tag != "equal":
                    for i in range(i1, i2):
                        w = words_a[i]
                        diff_rects.append(pymupdf.Rect(w[0] - 1.0, w[1] - 0.8, w[2] + 1.0, w[3] + 0.8))

            merged: list[pymupdf.Rect] = []
            for r in diff_rects:
                if (
                    merged
                    and abs(r.y0 - merged[-1].y0) <= 3.5
                    and abs(r.y1 - merged[-1].y1) <= 3.5
                    and r.x0 - merged[-1].x1 <= 10.0
                    and r.x0 >= merged[-1].x0 - 2.0
                ):
                    merged[-1] = merged[-1] | r
                else:
                    merged.append(r)

            if merged:
                shape = page_a.new_shape()
                for r in merged:
                    shape.draw_rect(r)
                shape.finish(color=(0.88, 0.65, 0.0), width=0.6, fill=(1.0, 0.93, 0.15), fill_opacity=0.45)
                shape.commit(overlay=True)

        pix = page_a.get_pixmap(dpi=dpi, alpha=False)
        return pix.tobytes("png")


@app.get("/api/pdf-page.png")
async def serve_pdf_page_png(
    path: str = Query(...),
    page: int = Query(1, ge=1),
    other: str = Query(""),
    other_page: int = Query(1, ge=1),
    highlight: int = Query(1),
    dpi: int = Query(130, ge=60, le=220),
):
    target = _resolve_pdf(path)
    other_target = _resolve_pdf(other) if other else None
    do_hl = bool(highlight) and other_target is not None and (other_target != target or other_page != page)
    png_bytes = await asyncio.to_thread(_render_page_png, target, page, other_target, other_page, do_hl, dpi)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/api/pdf-diff")
async def serve_pdf_diff(
    path: str = Query(...),
    other: str = Query(...),
    page: int = Query(1, ge=1),
    other_page: int = Query(1, ge=1),
):
    target = _resolve_pdf(path)
    other_target = _resolve_pdf(other)
    pdf_bytes = await asyncio.to_thread(_render_highlighted_page_pdf, target, other_target, page, other_page)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{target.stem}-p{page}-diff.pdf"'},
    )


@app.get("/api/pdf")
async def serve_pdf(path: str = Query(...)):
    target = _resolve_pdf(path)
    return FileResponse(
        target,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{target.name}"'},
    )


# ------------------------------------------------------------------ page-dedup DB endpoints


@app.get("/api/page-dedup/summary")
async def page_dedup_summary():
    if not PAGE_DEDUP_SUMMARY.is_file():
        raise HTTPException(404, "dedup/page_dedup_summary.json not found — run page_dedup.py first")
    raw = json.loads(PAGE_DEDUP_SUMMARY.read_text(encoding="utf-8"))
    manifest_urls = _load_manifest_urls()
    groups = []
    for idx, g in enumerate(raw.get("exact_doc_groups", []), 1):
        canon = g["canonical"]
        members = []
        for rel in g.get("members", []):
            fp = ROOT / rel
            exists = fp.is_file()
            p = Path(rel)
            members.append(
                {
                    "path": rel,
                    "name": p.name,
                    "dir": str(p.parent),
                    "crawl_url": _crawl_url_for(rel, manifest_urls),
                    "signals": ["body_hash"],
                    "is_canonical": rel == canon,
                    "size_bytes": fp.stat().st_size if exists else 0,
                    "exists": exists,
                }
            )
        groups.append(
            {
                "id": idx,
                "doc_hash": g["doc_hash"],
                "page_count": g["page_count"],
                "canonical": canon,
                "name": Path(canon).name,
                "size": len(members),
                "members": members,
            }
        )
    return {
        "generated_at": raw.get("generated_at"),
        "total_docs": raw.get("total_docs", 0),
        "total_pages": raw.get("total_pages", 0),
        "pages_by_kind": raw.get("pages_by_kind", {}),
        "exact_doc_duplicate_groups": raw.get("exact_doc_duplicate_groups", len(groups)),
        "exact_doc_duplicates_removable": raw.get("exact_doc_duplicates_removable", 0),
        "duplicate_page_clusters": raw.get("duplicate_page_clusters", 0),
        "redundant_pages_removable": raw.get("redundant_pages_removable", 0),
        "unique_extractable_pages": raw.get("unique_extractable_pages", 0),
        "exact_doc_groups": groups,
    }


@app.get("/api/page-dedup/clusters")
async def page_dedup_clusters(
    kind: str = Query("all"),
    q: str = Query(""),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    if not PAGE_DEDUP_DB.is_file():
        raise HTTPException(404, "dedup/page_dedup.db not found")
    conn = sqlite3.connect(str(PAGE_DEDUP_DB))
    try:
        where = ["1=1"]
        params: list = []
        if kind in ("text", "image_only", "boilerplate_blank"):
            where.append("c.kind = ?")
            params.append(kind)
        if q.strip():
            like = f"%{q.strip()}%"
            where.append("(c.sample_text LIKE ? OR d.rel_path LIKE ?)")
            params.extend([like, like])
        clause = " AND ".join(where)
        total = conn.execute(
            f"SELECT COUNT(*) FROM page_clusters c JOIN documents d ON d.doc_id = c.canonical_doc_id WHERE {clause}",
            params,
        ).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT c.body_hash, c.kind, c.doc_count, c.page_count, d.rel_path, c.canonical_page_num, c.sample_text
            FROM page_clusters c
            JOIN documents d ON d.doc_id = c.canonical_doc_id
            WHERE {clause}
            ORDER BY c.doc_count DESC, c.page_count DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    finally:
        conn.close()
    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "clusters": [
            {
                "body_hash": r[0],
                "kind": r[1],
                "doc_count": r[2],
                "page_count": r[3],
                "canonical_pdf": r[4],
                "canonical_name": Path(r[4]).name,
                "canonical_page": r[5],
                "sample_text": r[6] or "",
            }
            for r in rows
        ],
    }


@app.get("/api/page-dedup/cluster/{body_hash}")
async def page_dedup_cluster_detail(body_hash: str, limit: int = Query(250, ge=1, le=500)):
    if not PAGE_DEDUP_DB.is_file():
        raise HTTPException(404, "dedup/page_dedup.db not found")
    conn = sqlite3.connect(str(PAGE_DEDUP_DB))
    try:
        meta = conn.execute(
            "SELECT kind, doc_count, page_count, canonical_doc_id, canonical_page_num, sample_text FROM page_clusters WHERE body_hash = ?",
            (body_hash,),
        ).fetchone()
        if not meta:
            raise HTTPException(404, "Page cluster not found")
        canon_doc_id, canon_page = meta[3], meta[4]
        rows = conn.execute(
            """
            SELECT d.doc_id, d.rel_path, d.file_size, d.page_count, p.page_num, p.word_count
            FROM pages p
            JOIN documents d ON d.doc_id = p.doc_id
            WHERE p.body_hash = ?
            ORDER BY CASE WHEN d.doc_id = ? AND p.page_num = ? THEN 0 ELSE 1 END, d.rel_path, p.page_num
            LIMIT ?
            """,
            (body_hash, canon_doc_id, canon_page, limit),
        ).fetchall()
    finally:
        conn.close()
    manifest_urls = _load_manifest_urls()
    return {
        "body_hash": body_hash,
        "kind": meta[0],
        "doc_count": meta[1],
        "page_count": meta[2],
        "sample_text": meta[5] or "",
        "occurrences": [
            {
                "path": r[1],
                "name": Path(r[1]).name,
                "dir": str(Path(r[1]).parent),
                "crawl_url": _crawl_url_for(r[1], manifest_urls),
                "size_bytes": r[2],
                "doc_pages": r[3],
                "page_num": r[4],
                "word_count": r[5],
                "is_canonical": r[0] == canon_doc_id and r[4] == canon_page,
                "exists": (ROOT / r[1]).is_file(),
            }
            for r in rows
        ],
    }


# ------------------------------------------------------------------ exact page duplicates (exact_hash)


def _ensure_exact_clusters_table(conn: sqlite3.Connection) -> None:
    has_tbl = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='exact_page_clusters'"
    ).fetchone()
    if has_tbl and conn.execute("SELECT COUNT(*) FROM exact_page_clusters").fetchone()[0] > 0:
        return
    with conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS exact_page_clusters (
                exact_hash         TEXT PRIMARY KEY,
                kind               TEXT NOT NULL,
                doc_count          INTEGER NOT NULL,
                page_count         INTEGER NOT NULL,
                canonical_doc_id   INTEGER NOT NULL,
                canonical_page_num INTEGER NOT NULL,
                sample_text        TEXT
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_exact_clusters_counts ON exact_page_clusters(doc_count DESC, page_count DESC)"
        )
        conn.execute("DELETE FROM exact_page_clusters")
        conn.execute(
            """
            INSERT INTO exact_page_clusters(exact_hash, kind, doc_count, page_count, canonical_doc_id, canonical_page_num, sample_text)
            SELECT
                p.exact_hash,
                MIN(p.kind),
                COUNT(DISTINCT p.doc_id) AS doc_count,
                COUNT(*) AS page_count,
                MIN(p.doc_id) AS canonical_doc_id,
                (SELECT MIN(p2.page_num) FROM pages p2 WHERE p2.exact_hash = p.exact_hash AND p2.doc_id = MIN(p.doc_id)),
                MIN(p.sample_text)
            FROM pages p
            WHERE p.exact_hash IS NOT NULL
              AND p.kind IN ('text', 'image_only', 'boilerplate_blank')
            GROUP BY p.exact_hash
            HAVING COUNT(*) > 1
            """
        )


def _read_exact_reviews() -> dict:
    if not EXACT_PAGE_REVIEWS.is_file():
        return {}
    try:
        return json.loads(EXACT_PAGE_REVIEWS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_exact_reviews(reviews: dict) -> None:
    EXACT_PAGE_REVIEWS.parent.mkdir(parents=True, exist_ok=True)
    tmp = EXACT_PAGE_REVIEWS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(reviews, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, EXACT_PAGE_REVIEWS)


@app.get("/api/exact-pages/clusters")
async def exact_page_clusters(
    kind: str = Query("all"),
    status: str = Query("all"),
    q: str = Query(""),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    if not PAGE_DEDUP_DB.is_file():
        raise HTTPException(404, "dedup/page_dedup.db not found")
    raw_reviews = _read_exact_reviews()
    rule = raw_reviews.get("_rule") if isinstance(raw_reviews.get("_rule"), dict) else {}
    auto_approved = bool(rule.get("auto_approved"))
    reviews = {k: v for k, v in raw_reviews.items() if k != "_rule" and isinstance(v, dict)}

    conn = sqlite3.connect(str(PAGE_DEDUP_DB))
    try:
        _ensure_exact_clusters_table(conn)
        stats = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(page_count), 0), COALESCE(SUM(page_count - 1), 0) FROM exact_page_clusters"
        ).fetchone()
        where = ["1=1"]
        params: list = []
        if kind in ("text", "image_only", "boilerplate_blank"):
            where.append("c.kind = ?")
            params.append(kind)
        if q.strip():
            like = f"%{q.strip()}%"
            where.append("(c.sample_text LIKE ? OR d.rel_path LIKE ?)")
            params.extend([like, like])
        clause = " AND ".join(where)

        if status in ("approved", "disapproved", "unreviewed"):
            all_rows = conn.execute(
                f"""
                SELECT c.exact_hash, c.kind, c.doc_count, c.page_count, d.rel_path, c.canonical_page_num, c.sample_text
                FROM exact_page_clusters c
                JOIN documents d ON d.doc_id = c.canonical_doc_id
                WHERE {clause}
                ORDER BY c.doc_count DESC, c.page_count DESC
                """,
                params,
            ).fetchall()
            filtered = []
            for r in all_rows:
                st = reviews.get(r[0], {}).get("status", "")
                eff = st or ("approved" if auto_approved else "")
                if status == "unreviewed" and eff == "":
                    filtered.append(r)
                elif status != "unreviewed" and eff == status:
                    filtered.append(r)
            total = len(filtered)
            rows = filtered[offset : offset + limit]
        else:
            total = conn.execute(
                f"SELECT COUNT(*) FROM exact_page_clusters c JOIN documents d ON d.doc_id = c.canonical_doc_id WHERE {clause}",
                params,
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT c.exact_hash, c.kind, c.doc_count, c.page_count, d.rel_path, c.canonical_page_num, c.sample_text
                FROM exact_page_clusters c
                JOIN documents d ON d.doc_id = c.canonical_doc_id
                WHERE {clause}
                ORDER BY c.doc_count DESC, c.page_count DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
    finally:
        conn.close()

    manual_approved = sum(1 for v in reviews.values() if v.get("status") == "approved")
    disapproved_n = sum(1 for v in reviews.values() if v.get("status") == "disapproved")
    effective_approved = (stats[0] - disapproved_n) if auto_approved else manual_approved
    return {
        "total_clusters": stats[0],
        "total_pages_in_clusters": stats[1],
        "redundant_pages": stats[2],
        "approved": effective_approved,
        "manual_approved": manual_approved,
        "disapproved": disapproved_n,
        "auto_approved": auto_approved,
        "auto_approved_at": rule.get("approved_at"),
        "total": total,
        "offset": offset,
        "limit": limit,
        "reviews": reviews,
        "clusters": [
            {
                "exact_hash": r[0],
                "kind": r[1],
                "doc_count": r[2],
                "page_count": r[3],
                "canonical_pdf": r[4],
                "canonical_name": Path(r[4]).name,
                "canonical_page": r[5],
                "sample_text": r[6] or "",
            }
            for r in rows
        ],
    }


@app.get("/api/exact-pages/spot-check")
async def exact_page_spot_check(n: int = Query(20, ge=5, le=50), seed: int = Query(42)):
    """Return a stratified random sample of exact-hash clusters across text (2p, 3-20p, 21+p), image_only, and boilerplate_blank."""
    if not PAGE_DEDUP_DB.is_file():
        raise HTTPException(404, "dedup/page_dedup.db not found")
    rng = random.Random(seed)
    conn = sqlite3.connect(str(PAGE_DEDUP_DB))
    try:
        _ensure_exact_clusters_table(conn)
        rows = conn.execute(
            """
            SELECT c.exact_hash, c.kind, c.doc_count, c.page_count, d.rel_path, c.canonical_page_num, c.sample_text
            FROM exact_page_clusters c
            JOIN documents d ON d.doc_id = c.canonical_doc_id
            """
        ).fetchall()
    finally:
        conn.close()

    buckets: dict[str, list] = {
        "text_2p": [],
        "text_3_20": [],
        "text_21p": [],
        "image_only": [],
        "boilerplate_blank": [],
    }
    for r in rows:
        kind, pc = r[1], r[3]
        if kind == "image_only":
            buckets["image_only"].append(r)
        elif kind == "boilerplate_blank":
            buckets["boilerplate_blank"].append(r)
        elif pc == 2:
            buckets["text_2p"].append(r)
        elif pc <= 20:
            buckets["text_3_20"].append(r)
        else:
            buckets["text_21p"].append(r)

    quotas = [
        ("text_21p", 4),
        ("text_3_20", 5),
        ("text_2p", 6),
        ("image_only", 4),
        ("boilerplate_blank", 1),
    ]
    picked: list[tuple[str, tuple]] = []
    seen_hashes: set[str] = set()
    for name, q_n in quotas:
        pool = list(buckets[name])
        rng.shuffle(pool)
        for r in pool[:q_n]:
            picked.append((name, r))
            seen_hashes.add(r[0])

    # Top up if n > sum(quotas) or any bucket was short
    if len(picked) < n:
        rest = [r for r in rows if r[0] not in seen_hashes]
        rng.shuffle(rest)
        for r in rest[: n - len(picked)]:
            picked.append(("extra", r))

    return {
        "seed": seed,
        "count": len(picked),
        "clusters": [
            {
                "exact_hash": r[0],
                "kind": r[1],
                "stratum": stratum,
                "doc_count": r[2],
                "page_count": r[3],
                "canonical_pdf": r[4],
                "canonical_name": Path(r[4]).name,
                "canonical_page": r[5],
                "sample_text": r[6] or "",
            }
            for stratum, r in picked
        ],
    }


@app.post("/api/exact-pages/auto-approve")
async def exact_page_auto_approve(body: dict = Body(default={})):
    action = str(body.get("action") or "approve_all_unreviewed")
    raw = _read_exact_reviews()
    if action == "approve_all_unreviewed":
        raw["_rule"] = {
            "auto_approved": True,
            "approved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    elif action == "clear_auto_approved":
        raw.pop("_rule", None)
    else:
        raise HTTPException(400, "invalid action")
    _write_exact_reviews(raw)
    rule = raw.get("_rule") or {}
    return {"ok": True, "auto_approved": bool(rule.get("auto_approved")), "auto_approved_at": rule.get("approved_at")}


@app.get("/api/exact-pages/cluster/{exact_hash}")
async def exact_page_cluster_detail(exact_hash: str, limit: int = Query(250, ge=1, le=500)):
    if not PAGE_DEDUP_DB.is_file():
        raise HTTPException(404, "dedup/page_dedup.db not found")
    conn = sqlite3.connect(str(PAGE_DEDUP_DB))
    try:
        _ensure_exact_clusters_table(conn)
        meta = conn.execute(
            "SELECT kind, doc_count, page_count, canonical_doc_id, canonical_page_num, sample_text FROM exact_page_clusters WHERE exact_hash = ?",
            (exact_hash,),
        ).fetchone()
        if not meta:
            raise HTTPException(404, "Exact page cluster not found")
        canon_doc_id, canon_page = meta[3], meta[4]
        rows = conn.execute(
            """
            SELECT d.doc_id, d.rel_path, d.file_size, d.page_count, p.page_num, p.word_count
            FROM pages p
            JOIN documents d ON d.doc_id = p.doc_id
            WHERE p.exact_hash = ?
            ORDER BY CASE WHEN d.doc_id = ? AND p.page_num = ? THEN 0 ELSE 1 END, d.rel_path, p.page_num
            LIMIT ?
            """,
            (exact_hash, canon_doc_id, canon_page, limit),
        ).fetchall()
    finally:
        conn.close()
    manifest_urls = _load_manifest_urls()
    return {
        "exact_hash": exact_hash,
        "kind": meta[0],
        "doc_count": meta[1],
        "page_count": meta[2],
        "sample_text": meta[5] or "",
        "occurrences": [
            {
                "path": r[1],
                "name": Path(r[1]).name,
                "dir": str(Path(r[1]).parent),
                "crawl_url": _crawl_url_for(r[1], manifest_urls),
                "size_bytes": r[2],
                "doc_pages": r[3],
                "page_num": r[4],
                "word_count": r[5],
                "is_canonical": r[0] == canon_doc_id and r[4] == canon_page,
                "exists": (ROOT / r[1]).is_file(),
            }
            for r in rows
        ],
    }


@app.post("/api/exact-pages/review")
async def save_exact_page_review(body: dict = Body(...)):
    exact_hash = str(body.get("exact_hash") or "").strip()
    status = str(body.get("status") or "").strip()
    note = str(body.get("note") or "").strip()
    if not exact_hash:
        raise HTTPException(400, "exact_hash is required")
    if status not in ("", "approved", "disapproved"):
        raise HTTPException(400, "status must be approved, disapproved, or empty")
    reviews = _read_exact_reviews()
    if not status and not note:
        reviews.pop(exact_hash, None)
        entry = None
    else:
        entry = {
            "status": status,
            "note": note,
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        reviews[exact_hash] = entry
    _write_exact_reviews(reviews)
    return {"ok": True, "exact_hash": exact_hash, "review": entry}


ui = ROOT / "ui" / "dist"
if ui.exists():
    app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
