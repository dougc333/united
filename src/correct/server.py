"""Correction-loop server: POST a PDF page, get back corrected HTML plus the loop trace.

    bin/py -m uvicorn server:app --app-dir src/correct --port 8791
    curl -s localhost:8791/api/correct -H 'content-type: application/json' -d '{"pdf":"pdfs/<...>.pdf","page":1,"save":true}'
    curl -s localhost:8791/api/extract -F file=@table.png -F mode=text -F max_loop=3        # PNG or single-page PDF upload
    curl -s localhost:8791/api/extract -F file=@page.pdf -F mode=visual -F max_loop=4 -F include_render=true

Calls an OpenAI-compatible vision model (default Nous Portal). Env: NOUS_API_KEY, CORRECT_MODEL (default deepseek/deepseek-v4.1-flash), CORRECT_BASE_URL, CORRECT_API_KEY_ENV. Saved results: table-extraction/corrections/<pdf-stem>/pNNNN.{html,json}."""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

import extract_tables
import loop

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "table-extraction" / "corrections"
NAME = re.compile(r"^[\w.\-]+$")
lock = threading.Lock()
app = FastAPI(title="united correction loop")


class CorrectRequest(BaseModel):
    pdf: str = Field(description="path under pdfs/, e.g. pdfs/www.uhc.com/.../x.pdf")
    page: int = Field(ge=1, description="1-based page number")
    draft: str | None = Field(None, description="draft to correct; default is the PyMuPDF markdown for the page")
    draft_format: str = Field("markdown", pattern="^(markdown|html)$")
    max_iters: int = Field(3, ge=1, le=6)
    target: float = Field(0.98, gt=0, le=1, description="stop once the text-layer F1 reaches this")
    save: bool = False


def get_llm() -> loop.LLM:
    return loop.vision_llm


def safe_pdf(path: str) -> Path:
    p = (ROOT / path).resolve()
    if not p.is_relative_to((ROOT / "pdfs").resolve()) or p.suffix.lower() != ".pdf" or not p.is_file():
        raise HTTPException(404, "pdf not found under pdfs/")
    return p


def get_visual_llm() -> extract_tables.VisualLLM:
    return extract_tables.visual_llm


MAX_UPLOAD = 25 * 1024 * 1024


@app.post("/api/extract")
async def extract(file: UploadFile = File(..., description="PNG/JPEG image or a single-page PDF with a table"),
                  mode: str = Form("text", pattern="^(text|visual)$", description="text = word-checked text equivalent; visual = HTML+CSS checked by re-rendering"),
                  max_loop: int = Form(3, ge=1, le=8, description="maximum correction rounds"),
                  target: float | None = Form(None, gt=0, le=1, description="stop early at this score (text: word F1, visual: layout similarity)"),
                  page: int | None = Form(None, ge=1, description="page of a multi-page PDF; omit for a single-page PDF or an image"),
                  draft: str | None = Form(None, description="optional starting draft (markdown for text, HTML for visual)"),
                  include_render: bool = Form(False, description="visual mode: return the final rendering as base64 PNG"),
                  save: bool = Form(False),
                  text_model: loop.LLM = Depends(get_llm), visual_model: extract_tables.VisualLLM = Depends(get_visual_llm)):
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "file larger than 25 MB")
    try:
        res = extract_tables.extract(data, mode, max_loop, target, page, draft, text_model, visual_model, include_render)
    except extract_tables.BadInput as e:
        raise HTTPException(400, str(e)) from e
    res["filename"] = file.filename
    if save:
        import hashlib
        d = OUT / "uploads" / hashlib.sha1(data).hexdigest()[:12]
        with lock:
            d.mkdir(parents=True, exist_ok=True)
            if res["html"]:
                (d / f"{mode}.html").write_text(res["html"], encoding="utf-8")
            for t in res["tables"]:
                (d / f"{mode}-table-{t['index']}.csv").write_text(t["csv"], encoding="utf-8")
            (d / f"{mode}.json").write_text(json.dumps({k: v for k, v in res.items() if k not in ("html", "render_png_b64")}, indent=1), encoding="utf-8")
        res["saved"] = str(d.relative_to(ROOT))
    return res


@app.post("/api/verify")
async def verify(file: UploadFile = File(..., description="PNG/JPEG image or single-page PDF: the source page"),
                 html: str | None = Form(None, description="the HTML to check (e.g. Docling's page-NNN.html)"),
                 html_file: UploadFile | None = File(None, description="or the HTML as a file"),
                 page: int | None = Form(None, ge=1),
                 min_recall: float = Form(0.95, gt=0, le=1), min_precision: float = Form(0.95, gt=0, le=1),
                 min_similarity: float | None = Form(None, gt=0, le=1)):
    """Compare an existing HTML with its source page: word recall/precision against the text layer (OCR for images), layout similarity
    of the HTML rendered back, and table count vs PyMuPDF. No model is called."""
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "file larger than 25 MB")
    text = html if html is not None else ((await html_file.read()).decode("utf-8", "replace") if html_file else None)
    if not text:
        raise HTTPException(400, "send html or html_file")
    try:
        return extract_tables.verify(data, text, page, min_recall, min_precision, min_similarity)
    except extract_tables.BadInput as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/health")
def health():
    return {"ok": True, "model": loop.MODEL or None, "base_url": loop.BASE_URL, "api_key": bool(os.environ.get(loop.KEY_ENV))}


@app.post("/api/correct")
def correct(req: CorrectRequest, llm: loop.LLM = Depends(get_llm)):
    pdf = safe_pdf(req.pdf)
    try:
        png, text, default_draft = loop.page_inputs(pdf, req.page)
    except IndexError as e:
        raise HTTPException(404, str(e)) from e
    draft, fmt = (req.draft, req.draft_format) if req.draft is not None else (default_draft, "markdown")
    res = loop.correct_page(png, text, draft, fmt, llm, req.max_iters, req.target)
    res.update(pdf=req.pdf, page=req.page, model=loop.MODEL)
    if req.save and res["html"]:
        d = OUT / re.sub(r"[^\w.\-]+", "_", pdf.stem)[:120]
        with lock:
            d.mkdir(parents=True, exist_ok=True)
            (d / f"p{req.page:04d}.html").write_text(res["html"], encoding="utf-8")
            (d / f"p{req.page:04d}.json").write_text(json.dumps({k: v for k, v in res.items() if k != "html"}, indent=1), encoding="utf-8")
        res["saved"] = str((d / f"p{req.page:04d}.html").relative_to(ROOT))
    return res


@app.get("/api/corrections")
def corrections():
    if not OUT.is_dir():
        return []
    return [{"pdf": d.name, "pages": sorted(int(f.stem[1:]) for f in d.glob("p[0-9][0-9][0-9][0-9].json"))} for d in sorted(OUT.iterdir()) if d.is_dir()]


@app.get("/api/corrections/{name}/{page}")
def saved(name: str, page: int):
    if not NAME.match(name):
        raise HTTPException(404)
    f = OUT / name / f"p{page:04d}.json"
    h = f.with_suffix(".html")
    if not f.is_file() or not h.is_file():
        raise HTTPException(404)
    return {**json.loads(f.read_text(encoding="utf-8")), "html": h.read_text(encoding="utf-8")}
