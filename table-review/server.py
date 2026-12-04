"""Table review server: serves the PDF, the extracted tables of both engines, and stores which engine is better.

    bin/py -m uvicorn server:app --app-dir table-review --port 8790
    open http://127.0.0.1:8790/            (serves ui/dist after `cd table-review/ui && npm install && npm run build`)

Reads table-extraction/{pymupdf,docling}/<group>/<pdf>/ (written by src/table/extract_tables.py); writes only choices.json.
"""
import csv
import hashlib
import json
import re
import sys
import tempfile
import threading
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXT = ROOT / "table-extraction"
CHOICES = HERE / "choices.json"
BOOKMARK = HERE / "bookmark.json"   # only the latest bookmark is kept
ENGINES = ("pymupdf", "docling", "mineru")
FORMATS = {"csv": "text/csv", "md": "text/markdown", "html": "text/html"}
NAME = re.compile(r"^[\w.\-]+$")
FILE = re.compile(r"^(p\d{4}-t\d+|m\d{4}-\d{4}-\d+|x\d{4})$")  # per-page table, joined across pages (merged/), or drawn by hand (manual/)
lock = threading.Lock()
sys.path.insert(0, str(ROOT / "src" / "table"))
sys.path.insert(0, str(ROOT / "src"))
from extract_tables import clean_rows, to_csv, to_html, to_md  # noqa: E402
from merge_tables import norm, repeated_header_rows  # noqa: E402
app = FastAPI()

LAYOUTS = ROOT / "pdf-layouts.json"   # from src/make_60_groups/write_pdf_layouts.py
_LAY: dict = {"mtime": None, "by_path": {}}


def layout_info(source: str) -> dict | None:
    """The PDF's layout class and the sampled pages the two-column test flagged; source is the path relative to the project root."""
    if not LAYOUTS.exists():
        return None
    if _LAY["mtime"] != LAYOUTS.stat().st_mtime:
        _LAY["by_path"] = {r["path"]: r for r in json.loads(LAYOUTS.read_text())}
        _LAY["mtime"] = LAYOUTS.stat().st_mtime
    r = _LAY["by_path"].get(source)
    return {"layout": r["layout"], "two_col_pages": r["two_col_pages"], "pages": r["pages"], "scan": r.get("scan", "sampled")} if r else None


def key(group: str, pdf: str, page: int) -> str:
    return f"{group}/{pdf}/p{page:04d}"


def read_choices() -> dict:
    return json.loads(CHOICES.read_text()) if CHOICES.exists() else {}


def logical_tables(engine: str, folder: Path) -> list[dict]:
    """Tables of one PDF as the reviewer sees them: a table that continues over a page break is ONE entry (from merged/)."""
    meta = json.loads((folder / "tables.json").read_text())
    lay = json.loads((folder / "layout.json").read_text())["tables"] if (folder / "layout.json").exists() else {}
    mj = folder / "merged" / "merged.json"
    merged = json.loads(mj.read_text())["merged"] if mj.exists() else []
    chain_of = {m["members"][0]: m for m in merged}
    hidden = {f for m in merged for f in m["members"]}
    out = []
    for t in meta["tables"]:
        l = lay.get(t["file"], {})
        base = {"top": l["bbox"][1] if l else None, "page_h": l.get("page_h")}
        box = lambda f: {"page": lay[f]["page"], "bbox": lay[f]["bbox"], "page_w": lay[f]["page_w"], "page_h": lay[f]["page_h"]}
        if t["file"] in chain_of:
            m = chain_of[t["file"]]
            out.append({**base, "file": m["file"], "kind": "merged", "page": m["pages"][0], "pages": m["pages"], "rows": m["rows"], "cols": m["cols"],
                        "boxes": [box(f) for f in m["members"] if f in lay]})
        elif t["file"] not in hidden:
            out.append({**base, "file": t["file"], "kind": "page", "page": t["page"], "pages": [t["page"], t["page"]], "rows": t["rows"], "cols": t["cols"],
                        "boxes": [box(t["file"])] if l else []})
    mp = folder / "manual" / "manual.json"
    for m in (json.loads(mp.read_text())["manual"] if mp.exists() else []):
        b0 = m["boxes"][0]
        out.append({"top": b0["bbox"][1], "page_h": b0["page_h"], "file": m["file"], "kind": "manual", "page": m.get("anchor_page", m["pages"][0]),
                    "pages": m["pages"], "rows": m["rows"], "cols": m["cols"], "boxes": m["boxes"], "merged_from": m.get("merged_from")})
    return out


_HASH: dict[str, str | None] = {}


def table_hash(eng: str, group: str, pdf: str, file: str) -> str | None:
    """Fingerprint of a table's text (whitespace and case ignored); None for tables under 2 non-empty rows. Cached per file."""
    p = EXT / eng / group / pdf / ({"m": "merged", "x": "manual"}.get(file[0], ".")) / f"{file}.csv"
    k = str(p)
    if k not in _HASH:
        try:
            with p.open(newline="", encoding="utf-8") as f:
                rows = [[re.sub(r"\s+", " ", c).strip().lower() for c in r] for r in csv.reader(f)]
        except OSError:
            rows = []
        rows = [r for r in rows if any(r)]
        _HASH[k] = hashlib.md5(json.dumps(rows).encode()).hexdigest() if len(rows) >= 2 else None
    return _HASH[k]


def mark_duplicates(items: list[dict]) -> None:
    """Items whose main table has exactly the same text as an earlier item's get dup_of (the first item's key) and dup_total."""
    first: dict[str, str] = {}
    count: dict[str, int] = defaultdict(int)
    hashes: dict[str, str | None] = {}
    for i in items:
        h = None
        for eng in ENGINES:   # the biggest table of the first engine that has one
            ents = [e for e in i[eng] if e.get("file")]
            if ents:
                # a table joined across pages is compared as the whole merged table, never page by page
                e = max(ents, key=lambda e: (bool(e.get("pages") and e["pages"][1] > e["pages"][0]), (e.get("rows") or 0) * (e.get("cols") or 0)))
                h = table_hash(eng, i["group"], i["pdf"], e["file"])
                if h:
                    h = eng + h
                    break
        hashes[i["key"]] = h
        if h:
            count[h] += 1
    for i in items:
        h = hashes[i["key"]]
        i["dup_of"], i["dup_total"] = None, (count[h] if h else 1)
        if h:
            if h in first:
                i["dup_of"] = first[h]
            else:
                first[h] = i["key"]


@app.get("/api/items")
def items():
    """One item per (group, pdf, first page) that has a table in either engine; each engine lists its tables there."""
    found: dict[str, dict] = {}
    for eng in ENGINES:
        for meta_path in sorted((EXT / eng).glob("*/*/tables.json")):
            group, pdf = meta_path.parent.parent.name, meta_path.parent.name
            source = json.loads(meta_path.read_text())["source"]
            for t in logical_tables(eng, meta_path.parent):
                it = found.setdefault(key(group, pdf, t["page"]), {
                    "key": key(group, pdf, t["page"]), "group": group, "pdf": pdf, "page": t["page"], "source": source,
                    "source_abs": str(ROOT / source), "pymupdf": [], "docling": [], "mineru": [], "top": None, "page_h": None})
                it[eng].append({k: t.get(k) for k in ("file", "kind", "pages", "rows", "cols", "boxes", "merged_from")})
                if t["top"] is not None and t["pages"][0] == t["page"] and (it["top"] is None or t["top"] < it["top"]):
                    it["top"], it["page_h"] = t["top"], t["page_h"]
    done = {eng: {p.parent.parent.name + "/" + p.parent.name for p in (EXT / eng).glob("*/*/tables.json")} for eng in ENGINES}
    out = sorted(found.values(), key=lambda i: (i["group"], i["pdf"], i["page"], i["top"] or 0))
    for i in out:
        i["layout"] = layout_info(i["source"])
        i["docling_done"] = f"{i['group']}/{i['pdf']}" in done["docling"]
    mark_duplicates(out)
    bm = json.loads(BOOKMARK.read_text()) if BOOKMARK.exists() else None
    return {"items": out, "choices": read_choices(), "bookmark": bm}


@app.get("/api/pdf")
def pdf(path: str):
    p = (ROOT / path).resolve()
    if not p.is_relative_to((ROOT / "pdfs").resolve()) or p.suffix.lower() != ".pdf" or not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, media_type="application/pdf", headers={"Content-Disposition": "inline"})


def safe_pdf(path: str) -> Path:
    p = (ROOT / path).resolve()
    if not p.is_relative_to((ROOT / "pdfs").resolve()) or p.suffix.lower() != ".pdf" or not p.is_file():
        raise HTTPException(404)
    return p


@app.get("/api/pdfinfo")
def pdfinfo(path: str):
    import pymupdf
    with pymupdf.open(safe_pdf(path)) as d:
        return {"pages": len(d), "sizes": [[round(pg.rect.width, 2), round(pg.rect.height, 2)] for pg in d]}


@app.get("/api/render")
def render(path: str, page: int, scale: float = 1.6):
    """PNG of one PDF page (1-based), drawn with PyMuPDF; the UI overlays the extracted-table boxes on it."""
    import pymupdf
    with pymupdf.open(safe_pdf(path)) as d:
        if not 1 <= page <= len(d):
            raise HTTPException(404)
        png = d[page - 1].get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@app.get("/api/pagehtml")
def pagehtml(path: str, page: int, mode: str = "overlay", download: bool = False):
    """One PDF page as a self-contained HTML file (src/page_html.py): overlay, image, text, svg or flow."""
    import page_html
    pdf = safe_pdf(path)
    try:
        body = page_html.page_html(pdf, page, mode)
    except ValueError as e:
        raise HTTPException(400, str(e))
    headers = {"Content-Disposition": f'attachment; filename="{pdf.stem}-p{page}-{mode}.html"'} if download else {}
    return HTMLResponse(body, headers=headers)


# ---------------------------------------------------------------- tables drawn by hand: extract the table inside user-drawn boxes
_CONV = None
_conv_lock = threading.Lock()


def docling_rows(src: Path, page: int, bbox: list[float]) -> list[list[str]]:
    """Docling on just the boxed region: copy the region into a one-page PDF (text stays text) and convert that."""
    import pymupdf
    global _CONV
    with _conv_lock:
        if _CONV is None:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption
            _CONV = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(
                pipeline_options=PdfPipelineOptions(do_ocr=False, do_table_structure=True))})
        with pymupdf.open(src) as doc, tempfile.TemporaryDirectory() as tmp:
            pg = doc[page - 1]
            r = (pymupdf.Rect(bbox) + (-6, -6, 6, 6)) & pg.rect
            out = pymupdf.open()
            np_ = out.new_page(width=r.width, height=r.height)
            np_.show_pdf_page(np_.rect, doc, page - 1, clip=r)
            f = Path(tmp) / "box.pdf"
            out.save(f)
            res = _CONV.convert(str(f))
        tabs = res.document.tables
        if not tabs:
            return []
        best = max(tabs, key=lambda t: t.data.num_rows * t.data.num_cols)
        df = best.export_to_dataframe(res.document)
        cols = list(map(str, df.columns))
        rows = ([] if cols == [str(i) for i in range(len(cols))] else [cols]) + df.values.tolist()
        return clean_rows(rows)


_mineru_lock = threading.Lock()


def mineru_rows(src: Path, page: int, bbox: list[float]) -> list[list[str]]:
    """MinerU on just the boxed region: crop it into a one-page PDF (text stays text) and run the local mineru-kit (~15-30 s).
    Every table MinerU finds in the crop is stacked top to bottom into one grid."""
    import pymupdf
    import mineru_engine
    with _mineru_lock, pymupdf.open(src) as doc, tempfile.TemporaryDirectory() as tmp:
        pg = doc[page - 1]
        r = (pymupdf.Rect(bbox) + (-6, -6, 6, 6)) & pg.rect
        out = pymupdf.open()
        np_ = out.new_page(width=r.width, height=r.height)
        np_.show_pdf_page(np_.rect, doc, page - 1, clip=r)
        f = Path(tmp) / "box.pdf"
        out.save(f)
        tabs = sorted(mineru_engine.mineru_tables(f, [1]), key=lambda t: t["bbox"][1])
    rows = [row for t in tabs for row in clean_rows(t["rows"])]
    width = max((len(r) for r in rows), default=0)
    return [r + [""] * (width - len(r)) for r in rows]


def pymupdf_rows(src: Path, page: int, bbox: list[float]) -> list[list[str]]:
    import pymupdf
    with pymupdf.open(src) as doc:
        clip = pymupdf.Rect(bbox)
        for strategy in ("lines", "text"):
            tabs = doc[page - 1].find_tables(clip=clip, strategy=strategy).tables
            tabs = [t for t in tabs if t.row_count and t.col_count]
            if tabs:  # every table in the box, top to bottom, stacked into one (narrower ones padded)
                rows = [r for t in sorted(tabs, key=lambda t: t.bbox[1]) for r in clean_rows(t.extract())]
                width = max(len(r) for r in rows)
                return [r + [""] * (width - len(r)) for r in rows]
    return []


def join_pieces(pieces: list[list[list[str]]]) -> list[list[str]]:
    rows = [r for r in pieces[0]]
    head = [norm(r) for r in rows[:5]]
    for more in pieces[1:]:
        while more:
            k = repeated_header_rows(head, [norm(r) for r in more[:3]])
            if k:
                more = more[k:]
            elif not any(c.strip() for c in more[0]):
                more = more[1:]
            else:
                break
        rows += more
    return rows


def entry_rows(engine: str, folder: Path, file: str) -> list[list[str]]:
    import csv
    sub = {"m": "merged", "x": "manual"}.get(file[0], ".")
    with (folder / sub / f"{file}.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    if engine == "docling" and rows and rows[0] == [str(i) for i in range(len(rows[0]))]:
        rows = rows[1:]  # Docling's placeholder header
    return rows


def add_manual(folder: Path, rows: list[list[str]], boxes: list[dict], anchor: int, extra: dict | None = None) -> str:
    """Store one hand-made table in <pdf folder>/manual/ and return its file name (xNNNN, numbered per engine)."""
    with lock:
        mdir = folder / "manual"
        mdir.mkdir(exist_ok=True)
        mj = mdir / "manual.json"
        data = json.loads(mj.read_text()) if mj.exists() else {"manual": []}
        name = f"x{1 + max([int(m['file'][1:]) for m in data['manual']] or [0]):04d}"
        (mdir / f"{name}.csv").write_text(to_csv(rows), encoding="utf-8")
        (mdir / f"{name}.html").write_text(to_html(rows), encoding="utf-8")
        (mdir / f"{name}.md").write_text(to_md(rows), encoding="utf-8")
        data["manual"].append({"file": name, "pages": [boxes[0]["page"], boxes[-1]["page"]], "anchor_page": anchor, "rows": len(rows),
                               "cols": max((len(r) for r in rows), default=0), "boxes": boxes,
                               "created": datetime.now().astimezone().isoformat(timespec="seconds"), **(extra or {})})
        mj.write_text(json.dumps(data, indent=1))
    return name


@app.post("/api/manual")
def manual(body: dict = Body(...)):
    """Extract the table inside each user-drawn box with ONE engine. body: {group, pdf, source, engine, anchor_page,
    boxes: [{page, bbox:[x0,y0,x1,y1] in PDF points, origin top-left}]}. Each box becomes its own table portion (manual/xNNNN);
    the reviewer then picks portions and joins them with /api/manual/merge."""
    import pymupdf
    group, pdf, engine = str(body.get("group", "")), str(body.get("pdf", "")), body.get("engine")
    if not (NAME.match(group) and NAME.match(pdf)) or engine not in ENGINES:
        raise HTTPException(400, "bad group/pdf/engine")
    src = safe_pdf(str(body.get("source", "")))
    raw = body.get("boxes") or []
    if not 1 <= len(raw) <= 12:
        raise HTTPException(400, "1-12 boxes")
    boxes = []
    with pymupdf.open(src) as doc:
        for b in raw:
            page, bb = int(b["page"]), [float(v) for v in b["bbox"]]
            if not 1 <= page <= len(doc) or len(bb) != 4:
                raise HTTPException(400, "bad box")
            r = pymupdf.Rect(bb) & doc[page - 1].rect
            if r.width < 8 or r.height < 8:
                raise HTTPException(400, "box too small")
            boxes.append({"page": page, "bbox": [round(v, 2) for v in (r.x0, r.y0, r.x1, r.y1)],
                          "page_w": round(doc[page - 1].rect.width, 2), "page_h": round(doc[page - 1].rect.height, 2)})
    folder = EXT / engine / group / pdf
    if not folder.is_dir():
        if engine != "mineru":   # MinerU is run on demand, so it has no folder until the first hand-drawn extraction
            raise HTTPException(404, "no extraction folder for this PDF")
        folder.mkdir(parents=True)
        (folder / "tables.json").write_text(json.dumps({"source": str(src.relative_to(ROOT)), "engine": "mineru", "tables": [], "errors": []}))
    anchor = int(body.get("anchor_page") or min(b["page"] for b in boxes))
    out = []
    for b in sorted(boxes, key=lambda b: (b["page"], b["bbox"][1])):
        try:
            rows = {"pymupdf": pymupdf_rows, "docling": docling_rows, "mineru": mineru_rows}[engine](src, b["page"], b["bbox"])
        except Exception as e:  # noqa: BLE001
            out.append({"page": b["page"], "error": f"{type(e).__name__}: {str(e)[:160]}"})
            continue
        if not rows:
            out.append({"page": b["page"], "error": "no table found in the box"})
            continue
        out.append({"page": b["page"], "file": add_manual(folder, rows, [b], anchor), "rows": len(rows)})
    return {"key": key(group, pdf, anchor), "engine": engine, "boxes": out}


@app.post("/api/manual/merge")
def manual_merge(body: dict = Body(...)):
    """Join the chosen table portions (per-page tables or hand-drawn ones) of one engine into one table, in page order."""
    group, pdf, engine = str(body.get("group", "")), str(body.get("pdf", "")), body.get("engine")
    files = body.get("files") or []
    if not (NAME.match(group) and NAME.match(pdf)) or engine not in ENGINES or not 2 <= len(files) <= 30 \
            or not all(isinstance(f, str) and re.match(r"^(p\d{4}-t\d+|x\d{4})$", f) for f in files):
        raise HTTPException(400, "need 2+ portions (p####-t# or x####) of one engine")
    folder = EXT / engine / group / pdf
    by_file = {e["file"]: e for e in logical_tables(engine, folder)}
    missing = [f for f in files if f not in by_file or not by_file[f].get("boxes")]
    if missing:
        raise HTTPException(404, f"portions not found (or without a position): {missing}")
    chosen = sorted((by_file[f] for f in files), key=lambda e: (e["boxes"][0]["page"], e["boxes"][0]["bbox"][1]))
    rows = join_pieces([entry_rows(engine, folder, e["file"]) for e in chosen])
    boxes = [b for e in chosen for b in e["boxes"]]
    anchor = int(body.get("anchor_page") or chosen[0]["page"])
    name = add_manual(folder, rows, boxes, anchor, {"merged_from": [e["file"] for e in chosen]})
    return {"key": key(group, pdf, anchor), "engine": engine, "file": name, "rows": len(rows)}


@app.delete("/api/manual")
def manual_delete(group: str, pdf: str, file: str, engine: str):
    if not (NAME.match(group) and NAME.match(pdf) and re.match(r"^x\d{4}$", file)) or engine not in ENGINES:
        raise HTTPException(400)
    with lock:
        mdir = EXT / engine / group / pdf / "manual"
        mj = mdir / "manual.json"
        if mj.exists():
            data = json.loads(mj.read_text())
            data["manual"] = [m for m in data["manual"] if m["file"] != file]
            mj.write_text(json.dumps(data, indent=1))
            for ext in FORMATS:
                (mdir / f"{file}.{ext}").unlink(missing_ok=True)
    return {"ok": True}


@app.get("/api/table")
def table(engine: str, group: str, pdf: str, file: str, fmt: str):
    if engine not in ENGINES or fmt not in FORMATS or not (NAME.match(group) and NAME.match(pdf) and FILE.match(file)):
        raise HTTPException(400)
    p = EXT / engine / group / pdf / ({"m": "merged", "x": "manual"}.get(file[0], ".")) / f"{file}.{fmt}"
    if not p.is_file():
        raise HTTPException(404)
    return PlainTextResponse(p.read_text(encoding="utf-8"), media_type=FORMATS[fmt] + "; charset=utf-8")


@app.put("/api/choice")
def choice(body: dict = Body(...)):
    k, better = body.get("key", ""), body.get("better")
    if not re.match(r"^[\w.\-]+/[\w.\-]+/p\d{4}$", k) or better not in (*ENGINES, "tie", "neither", None):
        raise HTTPException(400)
    with lock:
        data = read_choices()
        if better is None:
            data.pop(k, None)
        else:
            data[k] = {"better": better, "note": str(body.get("note", ""))[:500], "at": datetime.now().astimezone().isoformat(timespec="seconds")}
        tmp = CHOICES.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
        tmp.replace(CHOICES)
    return {"ok": True, "count": len(data)}


@app.put("/api/bookmark")
def bookmark(body: dict = Body(...)):
    k = body.get("key", "")
    if not re.match(r"^[\w.\-]+/[\w.\-]+/p\d{4}$", k):
        raise HTTPException(400)
    bm = {"key": k, "at": datetime.now().astimezone().isoformat(timespec="seconds")}
    with lock:
        tmp = BOOKMARK.with_suffix(".tmp")
        tmp.write_text(json.dumps(bm, indent=1))
        tmp.replace(BOOKMARK)
    return bm


dist = HERE / "ui" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
