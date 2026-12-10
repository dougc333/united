"""Table review server: serves PDFs, extracted tables, gold/box-judge views, and group review proxies.

    bin/py -m uvicorn server:app --app-dir table-review --port 8790
    open http://127.0.0.1:8790/
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Callable

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXT = ROOT / "table-extraction"
CHOICES = HERE / "choices.json"
BOOKMARK = HERE / "bookmark.json"
ENGINES = ("pymupdf", "docling", "mineru")
FORMATS = {"csv": "text/csv", "md": "text/markdown", "html": "text/html"}
NAME = re.compile(r"^[\w.\-]+$")
FILE = re.compile(r"^(p\d{4}-t\d+|m\d{4}-\d{4}-\d+|x\d{4})$")
lock = threading.Lock()

sys.path.insert(0, str(ROOT / "src" / "table"))
sys.path.insert(0, str(ROOT / "src" / "dedup"))
sys.path.insert(0, str(ROOT / "src"))
from extract import clean_rows, mineru_tables, to_csv, to_html, to_md  # noqa: E402
from merge import norm, repeated_header_rows  # noqa: E402
import both_score  # noqa: E402

app = FastAPI()


@app.middleware("http")
async def no_stale_ui(request: Request, call_next):
    """index.html names the hashed JS bundle, so the browser must revalidate it on every load (else it keeps an old build)."""
    resp = await call_next(request)
    if request.url.path in ("/", "/index.html"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp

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


def slim_context(l: dict | None) -> dict | None:
    """The heading / caption box above a table (layout.json context_above), with the page it is on."""
    c = (l or {}).get("context_above")
    if not c or not c.get("bbox"):
        return None
    return {"heading": c.get("heading", ""), "heading_path": c.get("heading_path"), "caption": c.get("caption", ""),
            "bbox": c["bbox"], "page": l["page"], "page_w": l["page_w"], "page_h": l["page_h"]}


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
                        "boxes": [box(f) for f in m["members"] if f in lay], "context": slim_context(lay.get(m["members"][0]))})
        elif t["file"] not in hidden:
            out.append({**base, "file": t["file"], "kind": "page", "page": t["page"], "pages": [t["page"], t["page"]], "rows": t["rows"], "cols": t["cols"],
                        "boxes": [box(t["file"])] if l else [], "context": slim_context(l)})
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


_ITEMS_CACHE: dict = {"at": 0.0, "key": None, "data": None}


@app.get("/api/items")
def items(group: str = "", pdf: str = "", dedup: bool = False, refresh: bool = False):
    """One item per (group, pdf, first page) that has a table in either engine; each engine lists its tables there."""
    import time as _time
    now = _time.time()
    ck = (group, pdf, dedup)
    if not refresh and _ITEMS_CACHE["data"] is not None and _ITEMS_CACHE["key"] == ck and (now - _ITEMS_CACHE["at"]) < 30:
        return {**_ITEMS_CACHE["data"], "choices": read_choices(),
                "bookmark": json.loads(BOOKMARK.read_text()) if BOOKMARK.exists() else None}
    found: dict[str, dict] = {}
    pat = f"{group}/{pdf}/tables.json" if group and pdf and NAME.match(group) and NAME.match(pdf) else \
        f"{group}/*/tables.json" if group and NAME.match(group) else "*/*/tables.json"
    for eng in ENGINES:
        for meta_path in sorted((EXT / eng).glob(pat)):
            grp, pdf = meta_path.parent.parent.name, meta_path.parent.name
            try:
                source = json.loads(meta_path.read_text())["source"]
                ltabs = logical_tables(eng, meta_path.parent)
            except Exception:  # noqa: BLE001
                continue
            for t in ltabs:
                it = found.setdefault(key(grp, pdf, t["page"]), {
                    "key": key(grp, pdf, t["page"]), "group": grp, "pdf": pdf, "page": t["page"], "source": source,
                    "source_abs": str(ROOT / source), "pymupdf": [], "docling": [], "mineru": [], "top": None, "page_h": None})
                it[eng].append({k: t.get(k) for k in ("file", "kind", "pages", "rows", "cols", "boxes", "merged_from", "context")})
                if t["top"] is not None and t["pages"][0] == t["page"] and (it["top"] is None or t["top"] < it["top"]):
                    it["top"], it["page_h"] = t["top"], t["page_h"]
    done = {eng: {p.parent.parent.name + "/" + p.parent.name for p in (EXT / eng).glob(pat)} for eng in ENGINES}
    out = sorted(found.values(), key=lambda i: (i["group"], i["pdf"], i["page"], i["top"] or 0))
    for i in out:
        i["layout"] = layout_info(i["source"])
        i["docling_done"] = f"{i['group']}/{i['pdf']}" in done["docling"]
    if (dedup or len(out) <= 5000) and not pdf:   # a one-PDF reload cannot judge duplicates; the UI keeps the old flags
        mark_duplicates(out)
    else:
        for i in out:
            i["dup_of"], i["dup_total"] = None, 1
    _ITEMS_CACHE.update({"at": _time.time(), "key": ck, "data": {"items": out}})
    bm = json.loads(BOOKMARK.read_text()) if BOOKMARK.exists() else None
    return {"items": out, "choices": read_choices(), "bookmark": bm}


@app.get("/api/both-scores")
def both_scores():
    """PDFs that were run on both PyMuPDF and Docling (BothScoreWorkflow), keyed group/pdf, with their review gate."""
    rows = both_score.read_scores()
    return {"rows": rows, "summary": both_score.summary(rows)}


@app.get("/api/both-detail")
def both_detail(key: str):
    """Per-page table boxes of both engines for one scored PDF (key group/pdf), in PDF points, top-left origin."""
    row = both_score.read_scores().get(key)
    if not row or not NAME.match(row["group"]) or not NAME.match(row["pdf"]):
        raise HTTPException(404, "that PDF was not scored on both engines")
    pages: dict[int, dict] = {}
    secs: dict[str, dict] = {}
    for eng in ("pymupdf", "docling"):
        try:
            secs[eng] = json.loads((EXT / eng / row["group"] / row["pdf"] / "tables.json").read_text()).get("page_seconds") or {}
        except Exception:  # noqa: BLE001
            secs[eng] = {}
        try:
            lay = json.loads((EXT / eng / row["group"] / row["pdf"] / "layout.json").read_text()).get("tables") or {}
        except Exception:  # noqa: BLE001
            lay = {}
        for file, t in lay.items():
            pg = pages.setdefault(int(t["page"]), {"w": t.get("page_w"), "h": t.get("page_h"), "pymupdf": [], "docling": []})
            pg["w"], pg["h"] = pg["w"] or t.get("page_w"), pg["h"] or t.get("page_h")
            pg[eng].append({"file": file, "bbox": t["bbox"], "rows": t.get("rows"), "cols": t.get("cols"), "context": slim_context(t)})
    # seconds each engine spent on every page of the PDF (Docling's are its measured stage times shared out per page)
    return {"row": row, "pages": [{"page": n, **pages[n]} for n in sorted(pages)], "page_seconds": secs}


@app.put("/api/both-gate")
def both_gate(body: dict = Body(...)):
    """Approve / reject / reset one scored PDF: {key: "group/pdf", gate: pending_review|approved|rejected, note}."""
    try:
        return both_score.set_gate(str(body.get("key", "")), str(body.get("gate", "")), str(body.get("note", "")))
    except KeyError:
        raise HTTPException(404, "that PDF was not scored on both engines")
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---- whole-document Docling markdown review (<pdf_name>.md in table-extraction/docling/<group>/<pdf>/)
MD_REVIEW = EXT / "markdown-review.json"
TABLE_MD = re.compile(r"^p\d{4}-t\d+\.md$")
_MD_LOCK = threading.Lock()
_SRC_MAP: dict[tuple[str, str], str] = {}


def _md_sources() -> dict[tuple[str, str], str]:
    """(group, output folder name) -> source PDF path, for every PDF in every group (built once)."""
    if not _SRC_MAP:
        import extract
        for t in extract._tasks_from_group_dirs(None, None):
            _SRC_MAP[(t["group"], extract.safe(t["document_id"]))] = t["source"]
    return _SRC_MAP


def _md_reviews() -> dict:
    try:
        return json.loads(MD_REVIEW.read_text())
    except Exception:  # noqa: BLE001
        return {}


def _md_file(folder: Path) -> Path | None:
    """The whole-document markdown in an extraction folder: a .md that is not one of the per-table pNNNN-tN.md files."""
    for f in sorted(folder.glob("*.md")):
        if not TABLE_MD.match(f.name):
            return f
    return None


@app.get("/api/doc-markdown-list")
def doc_markdown_list():
    """Every PDF with a whole-document Docling markdown file, with its review gate."""
    src, rev, out = _md_sources(), _md_reviews(), []
    for gdir in sorted((EXT / "docling").glob("group-*")):
        for d in sorted(p for p in gdir.iterdir() if p.is_dir()):
            f = _md_file(d)
            if not f:
                continue
            key = f"{gdir.name}/{d.name}"
            r = rev.get(key) or {}
            out.append({"key": key, "group": gdir.name, "pdf": d.name, "source": src.get((gdir.name, d.name), ""),
                        "chars": f.stat().st_size, "gate": r.get("gate", "pending_review"), "note": r.get("note", "")})
    counts: dict[str, int] = defaultdict(int)
    for r in out:
        counts[r["gate"]] += 1
    return {"items": out, "counts": dict(counts)}


@app.get("/api/doc-markdown")
def doc_markdown(key: str):
    group, _, pdf = key.partition("/")
    if not NAME.match(group) or not NAME.match(pdf):
        raise HTTPException(404)
    f = _md_file(EXT / "docling" / group / pdf)
    if not f:
        raise HTTPException(404, "no whole-document markdown for that PDF")
    return {"key": key, "file": f.name, "md": f.read_text(encoding="utf-8"), "source": _md_sources().get((group, pdf), "")}


@app.put("/api/doc-markdown-gate")
def doc_markdown_gate(body: dict = Body(...)):
    """Approve / reject / reset one PDF's markdown: {key: "group/pdf", gate: pending_review|approved|rejected, note}."""
    key, gate = str(body.get("key", "")), str(body.get("gate", ""))
    group, _, pdf = key.partition("/")
    if gate not in ("pending_review", "approved", "rejected"):
        raise HTTPException(400, "gate must be pending_review, approved or rejected")
    if not NAME.match(group) or not NAME.match(pdf) or not _md_file(EXT / "docling" / group / pdf):
        raise HTTPException(404, "no markdown for that PDF")
    with _MD_LOCK:
        data = _md_reviews()
        if gate == "pending_review":
            data.pop(key, None)
        else:
            data[key] = {"gate": gate, "note": str(body.get("note", "")), "at": datetime.now().isoformat(timespec="seconds")}
        tmp = MD_REVIEW.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
        tmp.replace(MD_REVIEW)
    return {"key": key, "gate": gate}


# ---- Table Pages review: the per-page markdown produced by the Colab page job, beside the source page image ----
TP_TODO = EXT / "table-pages-todo.json"           # [{source, group, document_id, pages:[...]}] (copy of the Colab job's to-do list)
TP_MD = Path(os.environ.get("TABLE_PAGES_MD", EXT / "colab-md"))   # <TP_MD>/<source minus .pdf>/page-NNN.md (gcloud storage rsync of $BUCKET/md)
TP_REVIEW = EXT / "table-page-reviews.json"       # {"<source>#<page>": {gate, note, at}}
TP_GATES = ("pending_review", "approved", "rejected", "not_table")
_TP_LOCK = threading.Lock()
_TP: dict = {}


def _tp_pages() -> list[dict]:
    """Every (PDF, page) the Colab job converts, flagged 'docling' when Docling found a table there, else 'pymupdf' (built once)."""
    if "pages" not in _TP:
        import extract
        todo = json.loads(TP_TODO.read_text()) if TP_TODO.exists() else []
        out = []
        for j in todo:
            folder = EXT / "docling" / j["group"] / extract.safe(j["document_id"])
            dl = {int(m.group(1)) for f in folder.glob("p*-t*.md") if (m := re.match(r"^p(\d{4})-t\d+\.md$", f.name))} if folder.is_dir() else set()
            for pg in j["pages"]:
                out.append({"key": f"{j['source']}#{pg}", "source": j["source"], "group": j["group"], "pdf": j["document_id"],
                            "page": pg, "flag": "docling" if pg in dl else "pymupdf"})
        _TP["pages"] = out
    return _TP["pages"]


def _tp_md_path(source: str, page: int) -> Path:
    p = (TP_MD / source[:-4] / f"page-{page:03d}.md").resolve() if source.endswith(".pdf") else None
    if p is None or not p.is_relative_to(TP_MD.resolve()):
        raise HTTPException(404)
    return p


def _tp_reviews() -> dict:
    try:
        return json.loads(TP_REVIEW.read_text())
    except Exception:  # noqa: BLE001
        return {}


def _merged_boxes_on_page(engine: str, tables: list[dict], page: int) -> list[dict]:
    """Flatten the current page's pieces of merged logical tables for image overlays."""
    out = []
    for table in tables:
        if table.get("kind") != "merged":
            continue
        boxes = table.get("boxes") or []
        for part, box in enumerate(boxes, 1):
            if box.get("page") != page:
                continue
            out.append({
                "id": f"{engine}:{table['file']}", "engine": engine, "file": table["file"],
                "pages": table["pages"], "rows": table.get("rows"), "cols": table.get("cols"),
                "bbox": box["bbox"], "page_w": box["page_w"], "page_h": box["page_h"],
                "part": part, "parts": len(boxes),
            })
    return out


@app.get("/api/table-page-merged-boxes")
def table_page_merged_boxes(source: str, page: int):
    """Bounding boxes on this page that belong to tables merged across page boundaries."""
    item = next((it for it in _tp_pages() if it["source"] == source and it["page"] == page), None)
    if item is None:
        raise HTTPException(404, "not a table page in the to-do list")
    import extract
    boxes = []
    for engine in ENGINES:
        folder = EXT / engine / item["group"] / extract.safe(item["pdf"])
        if not (folder / "tables.json").is_file():
            continue
        boxes.extend(_merged_boxes_on_page(engine, logical_tables(engine, folder), page))
    return {"boxes": boxes}


TP_DUPS = EXT / "table-page-dups.json"            # versioned {"groups": {gid: [key, ...]}} for cross-document duplicates within one group
TP_DUPS_VERSION = 2
_TPD: dict = {"state": "idle", "of": {}, "groups": {}}


def _table_sig(md: str) -> str | None:
    """Fingerprint Markdown table contents, including substantial one-row tables.

    Docling sometimes collapses a real table into one giant row (the exact failure this
    review UI is meant to catch), so row count cannot be used as the validity test.
    Short one-row fragments are ignored to avoid grouping incidental layout snippets.
    """
    rows = []
    for line in md.splitlines():
        t = line.strip()
        if t.startswith("|"):
            cells = [c.strip().lower() for c in t.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) or c == "" for c in cells):
                continue
            cells = [re.sub(r"\s+", " ", c) for c in cells]
            if sum(bool(c) for c in cells) >= 2:
                rows.append("|".join(cells))
    normalized = "\n".join(rows)
    return hashlib.sha1(normalized.encode()).hexdigest() if len(re.sub(r"\W", "", normalized)) >= 80 else None


def _tp_duplicate_groups(pages: list[dict], markdown: Callable[[dict], str | None]) -> dict[str, list[str]]:
    """Exact table duplicates that occur in different documents of the same corpus group."""
    by: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for it in pages:
        md = markdown(it)
        sig = _table_sig(md) if md is not None else None
        if sig:
            by[(it["group"], sig)].append(it)
    groups = {}
    for (group, sig), members in by.items():
        if len({it["source"] for it in members}) < 2:
            continue
        gid = hashlib.sha1(f"{group}\0{sig}".encode()).hexdigest()[:12]
        groups[gid] = [it["key"] for it in members]
    return groups


def _tp_build_dups() -> None:
    try:
        def read_markdown(it: dict) -> str | None:
            f = _tp_md_path(it["source"], it["page"])
            return f.read_text(encoding="utf-8", errors="replace") if f.is_file() else None

        groups = _tp_duplicate_groups(_tp_pages(), read_markdown)
        TP_DUPS.write_text(json.dumps({"version": TP_DUPS_VERSION, "groups": groups}))
        _TPD["groups"] = groups
        _TPD["of"] = {k: g for g, keys in groups.items() for k in keys}
        _TPD["state"] = "ready"
    except Exception:  # noqa: BLE001
        _TPD["state"] = "idle"
        raise


def _tp_dups_start() -> None:
    if _TPD["state"] != "idle":
        return
    _TPD["state"] = "building"
    if TP_DUPS.exists():
        try:
            cached = json.loads(TP_DUPS.read_text())
            if cached.get("version") != TP_DUPS_VERSION:
                raise ValueError("stale duplicate cache")
            groups = cached["groups"]
            _TPD["groups"], _TPD["of"] = groups, {k: g for g, keys in groups.items() for k in keys}
            _TPD["state"] = "ready"
            return
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=_tp_build_dups, daemon=True).start()


@app.post("/api/table-page-dups/rebuild")
def table_page_dups_rebuild():
    """Recompute the duplicate groups (after pulling new markdown or regenerating pages)."""
    if _TPD["state"] == "building":
        return {"state": "building"}
    _TPD["state"] = "building"
    threading.Thread(target=_tp_build_dups, daemon=True).start()
    return {"state": "building"}


@app.get("/api/table-page-dup-group")
def table_page_dup_group(key: str):
    gid = _TPD["of"].get(key)
    rev = _tp_reviews()
    byk = {it["key"]: it for it in _tp_pages()}
    return {"group": gid, "members": [byk[k] | {"gate": (rev.get(k) or {}).get("gate", "pending_review")}
                                      for k in _TPD["groups"].get(gid, []) if k in byk] if gid else []}


@app.get("/api/table-pages")
def table_pages(gate: str = "pending_review", group: str = "", flag: str = "", has_md: str = "", q: str = "", dups: str = "", offset: int = 0, limit: int = 200):
    """Filtered, paged list of table pages with review state, plus whole-set counts."""
    _tp_dups_start()
    pages, rev = _tp_pages(), _tp_reviews()
    ql = q.lower()
    counts: dict[str, int] = defaultdict(int)
    out = []
    first_seen: set[str] = set()
    for it in pages:
        g = (rev.get(it["key"]) or {}).get("gate", "pending_review")
        counts[g] += 1
        gid = _TPD["of"].get(it["key"])
        n_dup = len(_TPD["groups"].get(gid, [])) if gid else 0
        if gate not in ("", "all") and g != gate:
            continue
        if group and it["group"] != group or flag and it["flag"] != flag or ql and ql not in it["source"].lower():
            continue
        if dups == "only" and not gid:
            continue
        if dups == "unique":  # one page per duplicate group, plus every page that has no duplicate
            if gid and gid in first_seen:
                continue
            if gid:
                first_seen.add(gid)
        out.append(it | {"gate": g, "dup_group": gid, "dup_n": n_dup})
    if has_md in ("yes", "no"):
        out = [it for it in out if _tp_md_path(it["source"], it["page"]).is_file() == (has_md == "yes")]
    groups = sorted({it["group"] for it in pages})
    return {"total": len(out), "counts": dict(counts), "all": len(pages), "groups": groups, "items": out[offset:offset + limit],
            "md_root": str(TP_MD), "md_root_exists": TP_MD.is_dir(),
            "dups": {"state": _TPD["state"], "groups": len(_TPD["groups"]), "pages": len(_TPD["of"])}}


FIX_ROOT = EXT / "doc-fixes"                      # <FIX_ROOT>/<source minus .pdf>/page-NNN.* for pages outside the Colab table-page set (Markdown Review)
_TP_KEYS: dict = {}


def _tp_keyset() -> set:
    if "k" not in _TP_KEYS:
        _TP_KEYS["k"] = {it["key"] for it in _tp_pages()}
    return _TP_KEYS["k"]


def _fix_orig(source: str, page: int) -> Path:
    """page-NNN.html for a Colab table page (in colab-md), else under doc-fixes/ (Docling run on that page when first needed)."""
    if f"{source}#{page}" in _tp_keyset():
        return _tp_md_path(source, page).with_suffix(".html")
    if not source.endswith(".pdf"):
        raise HTTPException(404)
    p = (FIX_ROOT / source[:-4] / f"page-{page:03d}.html").resolve()
    if not p.is_relative_to(FIX_ROOT.resolve()):
        raise HTTPException(404)
    return p


def _check_pdf_page(source: str, page: int) -> None:
    import pymupdf
    with pymupdf.open(safe_pdf(source)) as d:
        if not 1 <= page <= len(d):
            raise HTTPException(404, "page out of range")


_TP_VERSION = re.compile(r"^(orig|fixed|r\d+\.(iter-\d+|fixed))$")


def _tp_html_file(source: str, page: int, version: str = "") -> Path:
    """page-NNN.html (version ''/'orig'), page-NNN.fixed.html, or page-NNN.rN.iter-K.html / page-NNN.rN.fixed.html."""
    orig = _fix_orig(source, page)
    v = version or "orig"
    if not _TP_VERSION.match(v):
        raise HTTPException(400, "bad version")
    return orig if v == "orig" else orig.with_name(f"{orig.stem}.{v}.html")


def _tp_versions(source: str, page: int) -> dict:
    orig = _tp_html_file(source, page)
    meta_path = orig.with_name(f"{orig.stem}.corrections.json")
    versions = [{"id": "orig", "label": "Docling original", "exists": orig.is_file()}]
    runs = []
    if meta_path.is_file():
        runs = json.loads(meta_path.read_text()).get("runs", [])
    if orig.with_name(f"{orig.stem}.fixed.html").is_file():
        versions.append({"id": "fixed", "label": "fixed (latest accepted)", "exists": True})
    for r in runs:
        for it in r.get("iterations", []):
            if it.get("file"):
                bits = [f"run {r['run']} ({r['mode']})", f"iteration {it['iter']}", "accepted" if it.get("accepted") else "rejected"]
                if it.get("similarity") is not None:
                    bits.append(f"layout {it['similarity']}")
                if it.get("recall") is not None:
                    bits.append(f"recall {it['recall']}")
                versions.append({"id": f"r{r['run']}.iter-{it['iter']}", "label": " · ".join(bits), "exists": True})
    return {"versions": versions, "runs": runs}


def _tp_save_correction(orig: Path, page: int, res: dict, mode: str, max_loop: int) -> dict:
    """Write every iteration's HTML beside page-NNN.html and append the run to page-NNN.corrections.json (nothing is overwritten)."""
    stem = orig.stem
    meta_path = orig.with_name(f"{stem}.corrections.json")
    meta = json.loads(meta_path.read_text()) if meta_path.is_file() else {"runs": []}
    run = len(meta["runs"]) + 1
    iters = []
    for it in res.get("iterations", []):
        rec = {k: v for k, v in it.items() if k != "html"}
        if it.get("html"):
            fn = f"{stem}.r{run}.iter-{it['iter']}.html"
            orig.with_name(fn).write_text(it["html"], encoding="utf-8")
            rec["file"] = fn
        iters.append(rec)
    final = None
    if res.get("html") and res.get("improved"):
        final = f"{stem}.r{run}.fixed.html"
        orig.with_name(final).write_text(res["html"], encoding="utf-8")
        orig.with_name(f"{stem}.fixed.html").write_text(res["html"], encoding="utf-8")
    rec = {"run": run, "at": datetime.now().isoformat(timespec="seconds"), "mode": mode, "model": res.get("model"), "max_loop": max_loop,
           "target": res.get("target"), "draft": orig.name, "score": res.get("score"), "similarity": res.get("similarity"),
           "improved": bool(res.get("improved")), "iterations": iters, "final": final}
    meta["runs"].append(rec)
    tmp = meta_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(meta, indent=1))
    tmp.replace(meta_path)
    return rec


_TP_CORRECT_LOCK = threading.Lock()


# ---- Save a chosen version as the page's fixed HTML, and propagate the corrected table to pages with the same table ----
import html as _htmllib
from collections import Counter as _Counter
from concurrent.futures import ThreadPoolExecutor as _Pool
_ORIG_NAME = re.compile(r"^page-(\d{3})\.html$")
SAME_TABLE_MIN = 0.95          # word-multiset overlap needed to call two tables the same table
_PROP_CACHE: dict = {}


def _html_table_spans(html: str) -> list[tuple[int, int]]:
    spans, depth, start = [], 0, None
    for m in re.finditer(r"<(/?)table\b[^>]*>", html, re.I):
        if not m.group(1):
            if depth == 0:
                start = m.start()
            depth += 1
        elif depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                spans.append((start, m.end()))
                start = None
    return spans


def _html_table_text(frag: str) -> list[list[str]]:
    rows = []
    for r in re.findall(r"<tr\b.*?</tr>", frag, re.S | re.I):
        cells = [re.sub(r"\s+", " ", _htmllib.unescape(re.sub(r"<[^>]+>", " ", c))).strip().lower()
                 for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", r, re.S | re.I)]
        if any(cells):
            rows.append(cells)
    return rows


def _html_table_tokens(frag: str) -> "_Counter[str]":
    return _Counter(re.findall(r"\w+", " ".join(" ".join(r) for r in _html_table_text(frag))))


def _same_table(a: "_Counter[str]", b: "_Counter[str]") -> float:
    """Word-multiset overlap in 0..1, or 0 unless every number (any token with a digit) matches exactly. Ignores how the table is laid out,
    so a table Docling collapsed into one row matches the same table split into rows, but a different plan's amounts never do."""
    if sum(a.values()) < 25:
        return 0.0
    if {k: v for k, v in a.items() if any(c.isdigit() for c in k)} != {k: v for k, v in b.items() if any(c.isdigit() for c in k)}:
        return 0.0
    hi = sum((a | b).values())
    return sum((a & b).values()) / hi if hi else 0.0


def _scan_same_tables(tokens: "_Counter[str]", exclude: tuple[str, int]) -> list[tuple[str, int, list[int]]]:
    """Every page-NNN.html (Colab pages and doc-fixes) with a table that is the same table as `tokens`: [(source, page, [table indexes])]."""
    probes = [w.lower() for w in sorted(tokens, key=len, reverse=True) if w.isalpha()][:3]
    files = []
    for root in (TP_MD, FIX_ROOT):
        if root.is_dir():
            for dirpath, _, names in os.walk(root):
                files += [(root, Path(dirpath, n), int(m.group(1))) for n in names if (m := _ORIG_NAME.match(n))]

    def check(item):
        root, f, pg = item
        src = str(f.parent.relative_to(root)) + ".pdf"
        if (src, pg) == exclude:
            return None
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        low = t.lower()
        if any(w not in low for w in probes):
            return None
        hits = [i for i, (a_, b_) in enumerate(_html_table_spans(t)) if _same_table(tokens, _html_table_tokens(t[a_:b_])) >= SAME_TABLE_MIN]
        return (src, pg, hits) if hits else None

    with _Pool(8) as ex:
        return [r for r in ex.map(check, files) if r]


@app.post("/api/page-fix-save")
def page_fix_save(body: dict = Body(...)):
    """{source, page, version}: make that version (even one the loop rejected) the page's saved corrected HTML, page-NNN.fixed.html."""
    source, page, version = str(body.get("source", "")), int(body.get("page", 0)), str(body.get("version", ""))
    _check_pdf_page(source, page)
    if version in ("", "orig"):
        raise HTTPException(400, "pick a corrected version, not the Docling original")
    src_file = _tp_html_file(source, page, version)
    if not src_file.is_file():
        raise HTTPException(404, "that version does not exist")
    orig = _fix_orig(source, page)
    dest = orig.with_name(f"{orig.stem}.fixed.html")
    if src_file != dest:
        dest.write_text(src_file.read_text(encoding="utf-8"), encoding="utf-8")
    meta_path = orig.with_name(f"{orig.stem}.corrections.json")
    meta = json.loads(meta_path.read_text()) if meta_path.is_file() else {"runs": []}
    meta["chosen"] = {"version": version, "at": datetime.now().isoformat(timespec="seconds"), "manual": True}
    meta.pop("propagated_from", None)
    meta_path.write_text(json.dumps(meta, indent=1))
    return {"saved": dest.name, **_tp_versions(source, page)}


@app.post("/api/page-fix-propagate")
def page_fix_propagate(body: dict = Body(...)):
    """{source, page, apply}: find pages whose Docling HTML has the same table(s) this page's saved fix changed (same words and numbers,
    however the table is laid out) and, with apply=true, write page-NNN.fixed.html there with that table replaced. Docling originals are kept;
    pages with their own hand-saved fix are never touched."""
    source, page, apply_ = str(body.get("source", "")), int(body.get("page", 0)), bool(body.get("apply"))
    _check_pdf_page(source, page)
    orig = _fix_orig(source, page)
    fixed = orig.with_name(f"{orig.stem}.fixed.html")
    if not orig.is_file() or not fixed.is_file():
        raise HTTPException(400, "save a corrected version for this page first (Use this version)")
    oh, fh = orig.read_text(encoding="utf-8"), fixed.read_text(encoding="utf-8")
    o_tabs = [(a_, b_, _html_table_tokens(oh[a_:b_])) for a_, b_ in _html_table_spans(oh)]
    f_tabs = [(a_, b_, _html_table_tokens(fh[a_:b_])) for a_, b_ in _html_table_spans(fh)]
    used: set[int] = set()
    changes = []   # (original table tokens, corrected table html)
    for oa, ob, ot in o_tabs:
        if sum(ot.values()) < 25:
            continue
        best, bj = 0.0, None
        for j, (_, _, ft) in enumerate(f_tabs):
            if j in used or not ft:
                continue
            sim = sum((ot & ft).values()) / max(1, sum((ot | ft).values()))
            if sim > best:
                best, bj = sim, j
        if bj is not None and best >= 0.6:
            used.add(bj)
            if f_tabs[bj][2] != ot:
                changes.append((ot, fh[f_tabs[bj][0]:f_tabs[bj][1]]))
    key = (source, page, fixed.stat().st_mtime_ns)
    if key not in _PROP_CACHE:
        _PROP_CACHE.clear()
        _PROP_CACHE[key] = [(ci, _scan_same_tables(ot, (source, page))) for ci, (ot, _) in enumerate(changes)]
    found = _PROP_CACHE[key]
    targets = [(src, pg, ci, hits) for ci, res in found for src, pg, hits in res]
    result = {"tables_changed": len(changes), "pages": len({(t[0], t[1]) for t in targets}), "documents": len({t[0] for t in targets}),
              "sample": [f"{t[0].rsplit('/', 1)[-1]} p{t[1]}" for t in targets[:12]]}
    if not apply_ or not targets:
        return result | {"applied": 0, "skipped_manual": 0}
    applied = skipped = 0
    per_page: dict[tuple[str, int], list] = defaultdict(list)
    for src, pg, ci, hits in targets:
        per_page[(src, pg)].append((ci, hits))
    for (src2, pg2), items in per_page.items():
        o2 = _fix_orig(src2, pg2)
        if not o2.is_file():
            continue
        f2 = o2.with_name(f"{o2.stem}.fixed.html")
        m2 = o2.with_name(f"{o2.stem}.corrections.json")
        meta2 = json.loads(m2.read_text()) if m2.is_file() else {"runs": []}
        if f2.is_file() and "propagated_from" not in meta2:
            skipped += 1                                  # this page has its own saved fix
            continue
        base = o2.read_text(encoding="utf-8")             # always start from the Docling original so a re-run is idempotent
        spans = _html_table_spans(base)
        repl = {i: changes[ci][1] for ci, hits in items for i in hits}
        out, last = [], 0
        for i, (a_, b_) in enumerate(spans):
            if i in repl:
                out += [base[last:a_], repl[i]]
                last = b_
        out.append(base[last:])
        f2.write_text("".join(out), encoding="utf-8")
        meta2["propagated_from"] = {"key": f"{source}#{page}", "at": datetime.now().isoformat(timespec="seconds")}
        m2.write_text(json.dumps(meta2, indent=1))
        applied += 1
    return result | {"applied": applied, "skipped_manual": skipped}


@app.get("/api/table-page-versions")
def table_page_versions(source: str, page: int):
    return _tp_versions(source, page)


@app.post("/api/table-page-correct")
def table_page_correct(body: dict = Body(...)):
    """{source, page, mode: visual|text, max_loop 1-5}: correct the page's Docling HTML against its source page with the model loop.
    Calls the vision model (costs money). Each iteration's HTML is kept beside page-NNN.html."""
    import pymupdf
    sys.path.insert(0, str(ROOT / "src" / "correct"))
    import extract_tables
    source, page = str(body.get("source", "")), int(body.get("page", 0))
    mode, max_loop = str(body.get("mode", "visual")), int(body.get("max_loop", 3))
    if mode not in ("visual", "text") or not 1 <= max_loop <= 5:
        raise HTTPException(400, "mode must be visual|text and max_loop 1-5")
    _check_pdf_page(source, page)
    orig = _tp_html_file(source, page)
    is_table_page = f"{source}#{page}" in _tp_keyset()
    if not orig.is_file() and is_table_page:
        raise HTTPException(404, "no Docling HTML for that page to correct")
    if not os.environ.get(extract_tables.KEY_ENV):
        raise HTTPException(400, f"{extract_tables.KEY_ENV} is not set in the review server's environment")
    if not _TP_CORRECT_LOCK.acquire(blocking=False):
        raise HTTPException(409, "a correction is already running; wait for it to finish")
    try:
        with pymupdf.open(safe_pdf(source)) as src:
            out = pymupdf.open()
            out.insert_pdf(src, from_page=page - 1, to_page=page - 1)
            data = out.tobytes()
        if not orig.is_file():                      # page outside the Colab set: run Docling on the whole page first (no model cost)
            md0, html0 = _docling_md_html(data)
            orig.parent.mkdir(parents=True, exist_ok=True)
            orig.write_text(html0, encoding="utf-8")
            orig.with_suffix(".md").write_text(md0, encoding="utf-8")
        res = extract_tables.extract(data, mode, max_loop, None, None, orig.read_text(encoding="utf-8"),
                                     keep_html=True, draft_format="html")
        rec = _tp_save_correction(orig, page, res, mode, max_loop)
    except extract_tables.BadInput as e:
        raise HTTPException(400, str(e))
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"correction failed: {type(e).__name__}: {str(e)[:200]}")
    finally:
        _TP_CORRECT_LOCK.release()
    return {"run": rec, **_tp_versions(source, page)}


@app.get("/api/table-page-html")
def table_page_html(source: str, page: int, version: str = ""):
    f = _tp_html_file(source, page, version)
    if not f.is_file():
        raise HTTPException(404, "no HTML for that page yet (not converted, or not pulled from the bucket)")
    return {"html": f.read_text(encoding="utf-8")}


@app.get("/api/table-page-md")
def table_page_md(source: str, page: int):
    f = _tp_md_path(source, page)
    if not f.is_file():
        raise HTTPException(404, "no markdown for that page yet (not converted, or not pulled from the bucket)")
    return {"md": f.read_text(encoding="utf-8")}


@app.put("/api/table-page-gate")
def table_page_gate(body: dict = Body(...)):
    """{source, page, gate: pending_review|approved|rejected|not_table, note}."""
    source, page, gate = str(body.get("source", "")), int(body.get("page", 0)), str(body.get("gate", ""))
    key = f"{source}#{page}"
    if gate not in TP_GATES:
        raise HTTPException(400, f"gate must be one of {TP_GATES}")
    if not any(it["key"] == key for it in _tp_pages()):
        raise HTTPException(404, "not a table page in the to-do list")
    keys = [key]
    note = str(body.get("note", ""))
    if body.get("apply_to_duplicates"):
        gid = _TPD["of"].get(key)
        keys += [k for k in _TPD["groups"].get(gid, []) if k != key] if gid else []
    with _TP_LOCK:
        data = _tp_reviews()
        applied = 0
        for k in keys:
            if k != key and (data.get(k) or {}).get("gate") not in (None, "pending_review"):
                continue   # never overwrite a decision already made on a duplicate
            applied += 1
            if gate == "pending_review":
                data.pop(k, None)
            else:
                data[k] = {"gate": gate, "note": note if k == key else f"same table as {key}", "at": datetime.now().isoformat(timespec="seconds")}
        tmp = TP_REVIEW.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
        tmp.replace(TP_REVIEW)
    return {"key": key, "gate": gate, "applied": applied}


# ---- Table Pages: bounding boxes on rejected pages, a single-page cropped PDF per box, and Docling on that crop ----
TP_BOXES = EXT / "table-page-boxes.json"          # {"<source>#<page>": [[x0,y0,x1,y1], ...]} as fractions of the page (0..1, origin top-left)
TP_CROPS = EXT / "table-page-crops"               # <TP_CROPS>/<source minus .pdf>/page-NNN-box-K.{pdf,md,html}
DOCLING_URL = os.environ.get("DOCLING_URL", "http://127.0.0.1:5001")
_TPB_LOCK = threading.Lock()


def _tp_boxes() -> dict:
    try:
        return json.loads(TP_BOXES.read_text())
    except Exception:  # noqa: BLE001
        return {}


def _crop_base(source: str, page: int, index: int) -> Path:
    if not source.endswith(".pdf"):
        raise HTTPException(404)
    base = (TP_CROPS / source[:-4] / f"page-{page:03d}-box-{index + 1}").resolve()
    if not base.is_relative_to(TP_CROPS.resolve()):
        raise HTTPException(404)
    return base


def _crop_result(base: Path) -> dict | None:
    if not base.with_suffix(".md").is_file():
        return None
    return {"md": base.with_suffix(".md").read_text(encoding="utf-8"),
            "html": base.with_suffix(".html").read_text(encoding="utf-8") if base.with_suffix(".html").is_file() else "",
            "pdf": str(base.with_suffix(".pdf").relative_to(TP_CROPS.resolve()))}


@app.get("/api/table-page-boxes")
def table_page_boxes(source: str, page: int):
    """The saved boxes for one page plus any Docling results already produced for them."""
    boxes = _tp_boxes().get(f"{source}#{page}", [])
    results = {}
    for i in range(len(boxes)):
        r = _crop_result(_crop_base(source, page, i))
        if r:
            results[i] = r
    return {"boxes": boxes, "results": results}


@app.put("/api/table-page-boxes")
def table_page_boxes_put(body: dict = Body(...)):
    """{source, page, boxes: [[x0,y0,x1,y1], ...]} in page fractions."""
    source, page = str(body.get("source", "")), int(body.get("page", 0))
    key = f"{source}#{page}"
    _check_pdf_page(source, page)
    boxes = []
    for b in body.get("boxes", []):
        x0, y0, x1, y1 = (min(1.0, max(0.0, float(v))) for v in b)
        if x1 - x0 > 0.005 and y1 - y0 > 0.005:
            boxes.append([round(min(x0, x1), 4), round(min(y0, y1), 4), round(max(x0, x1), 4), round(max(y0, y1), 4)])
    with _TPB_LOCK:
        data = _tp_boxes()
        if boxes:
            data[key] = boxes
        else:
            data.pop(key, None)
        tmp = TP_BOXES.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
        tmp.replace(TP_BOXES)
    return {"key": key, "boxes": boxes}


def _docling_md_html(pdf_bytes: bytes) -> tuple[str, str]:
    import httpx
    from docling_core.types.doc import DoclingDocument
    try:
        resp = httpx.post(DOCLING_URL + "/v1/convert/file", timeout=600, files={"files": ("page.pdf", pdf_bytes, "application/pdf")},
                          data={"to_formats": "json", "do_ocr": "false", "include_images": "false", "do_table_structure": "true"})
        resp.raise_for_status()
        doc = DoclingDocument.model_validate(resp.json()["document"]["json_content"])
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"docling-serve at {DOCLING_URL} failed: {type(e).__name__}: {str(e)[:200]}")
    return doc.export_to_markdown(page_no=1), doc.export_to_html(page_no=1)


@app.post("/api/table-page-crop-run")
def table_page_crop_run(body: dict = Body(...)):
    """{source, page, index, box:[x0,y0,x1,y1] fractions}: write a one-page PDF cropped to the box, run docling-serve on it,
    save page-NNN-box-K.{pdf,md,html} and return them."""
    import time as _time
    import httpx
    import pymupdf
    from docling_core.types.doc import DoclingDocument
    source, page, index = str(body.get("source", "")), int(body.get("page", 0)), int(body.get("index", 0))
    x0, y0, x1, y1 = (min(1.0, max(0.0, float(v))) for v in body.get("box", []))
    if x1 - x0 < 0.005 or y1 - y0 < 0.005:
        raise HTTPException(400, "box is too small")
    _check_pdf_page(source, page)
    src_path = safe_pdf(source)
    base = _crop_base(source, page, index)
    base.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(src_path) as src:
        if not 1 <= page <= len(src):
            raise HTTPException(404)
        out = pymupdf.open()
        out.insert_pdf(src, from_page=page - 1, to_page=page - 1)
    pg = out[0]
    r = pg.rect
    pg.set_cropbox(pymupdf.Rect(r.x0 + x0 * r.width, r.y0 + y0 * r.height, r.x0 + x1 * r.width, r.y0 + y1 * r.height))
    out.save(str(base.with_suffix(".pdf")), garbage=3, deflate=True)
    out.close()
    t0 = _time.time()
    try:
        resp = httpx.post(DOCLING_URL + "/v1/convert/file", timeout=600,
                          files={"files": ("crop.pdf", base.with_suffix(".pdf").read_bytes(), "application/pdf")},
                          data={"to_formats": "json", "do_ocr": "false", "include_images": "false", "do_table_structure": "true"})
        resp.raise_for_status()
        body_json = resp.json()
        doc = DoclingDocument.model_validate(body_json["document"]["json_content"])
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"docling-serve at {DOCLING_URL} failed: {type(e).__name__}: {str(e)[:200]}")
    md, html = doc.export_to_markdown(page_no=1), doc.export_to_html(page_no=1)
    base.with_suffix(".md").write_text(md, encoding="utf-8")
    base.with_suffix(".html").write_text(html, encoding="utf-8")
    return {"md": md, "html": html, "pdf": str(base.with_suffix(".pdf").relative_to(TP_CROPS.resolve())), "seconds": round(_time.time() - t0, 1)}


@app.get("/api/table-crop-file")
def table_crop_file(rel: str):
    p = (TP_CROPS / rel).resolve()
    if not p.is_relative_to(TP_CROPS.resolve()) or not p.is_file() or p.suffix not in (".pdf", ".md", ".html"):
        raise HTTPException(404)
    return FileResponse(p)


# ---- Figure Pages review: pages flagged by src/figures/detect_figures.py, labelled by hand ----
FP_DET = EXT / "figure-detection.jsonl"
FP_SAMPLE = EXT / "figure-sample" / "sample.json"
FP_REVIEW = EXT / "figure-page-reviews.json"      # {"<pdf>#<page>": {label, note, at}}
FP_LABELS = ("pending", "chart", "diagram", "illustration", "not_figure")
_FP_LOCK = threading.Lock()
_FP: dict = {}


def _fp_rule(r: dict) -> str:
    if r.get("n_geha_img", 0) > 0:
        return "raster"
    if r.get("n_curve", 0) >= 50 and r.get("n_fills", 0) >= 3 and r.get("draw_frac", 0) >= 0.10:
        return "vector"
    return ""


def _fp_pages() -> list[dict]:
    """Candidate figure pages: embedded raster figures (geha rule) or strict vector graphics. Built once."""
    if "pages" not in _FP:
        out, sample = [], set()
        if FP_SAMPLE.exists():
            sample = {f"{r['pdf']}#{r['page']}" for r in json.loads(FP_SAMPLE.read_text())}
        if FP_DET.exists():
            for line in FP_DET.read_text().splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                rule = _fp_rule(r) if "error" not in r and r.get("page") else ""
                if not rule:
                    continue
                key = f"{r['pdf']}#{r['page']}"
                parts = r["pdf"].split("/")
                out.append({"key": key, "source": r["pdf"], "pdf": parts[-1][:-4] if parts[-1].endswith(".pdf") else parts[-1],
                            "host": parts[1] if len(parts) > 1 else "", "page": r["page"], "rule": rule, "sample": key in sample,
                            "m": {k: r.get(k) for k in ("n_img", "img_frac", "img_w", "img_h", "n_geha_img", "n_draw", "n_rect", "n_line", "n_curve", "draw_frac")}})
        _FP["pages"] = out
    return _FP["pages"]


def _fp_reviews() -> dict:
    try:
        return json.loads(FP_REVIEW.read_text())
    except Exception:  # noqa: BLE001
        return {}


@app.get("/api/figure-pages")
def figure_pages(label: str = "pending", rule: str = "", q: str = "", sample: str = "", offset: int = 0, limit: int = 200):
    """Filtered, paged candidate figure pages with review state; `rule` is raster|vector, `sample`=yes limits to the 200-page sample."""
    pages, rev = _fp_pages(), _fp_reviews()
    ql = q.lower()
    counts: dict[str, int] = defaultdict(int)
    out = []
    for it in pages:
        lab = (rev.get(it["key"]) or {}).get("label", "pending")
        counts[lab] += 1
        if label not in ("", "all") and lab != label:
            continue
        if rule and it["rule"] != rule or sample == "yes" and not it["sample"] or ql and ql not in it["source"].lower():
            continue
        out.append(it | {"label": lab})
    by_rule = {r: sum(1 for it in pages if it["rule"] == r) for r in ("raster", "vector")}
    return {"total": len(out), "all": len(pages), "counts": dict(counts), "by_rule": by_rule, "items": out[offset:offset + limit],
            "detection_exists": FP_DET.exists()}


@app.put("/api/figure-page-label")
def figure_page_label(body: dict = Body(...)):
    """{source, page, label: pending|chart|diagram|illustration|not_figure, note}."""
    source, page, label = str(body.get("source", "")), int(body.get("page", 0)), str(body.get("label", ""))
    key = f"{source}#{page}"
    if label not in FP_LABELS:
        raise HTTPException(400, f"label must be one of {FP_LABELS}")
    if not any(it["key"] == key for it in _fp_pages()):
        raise HTTPException(404, "not a candidate figure page")
    with _FP_LOCK:
        data = _fp_reviews()
        if label == "pending":
            data.pop(key, None)
        else:
            data[key] = {"label": label, "note": str(body.get("note", "")), "at": datetime.now().isoformat(timespec="seconds")}
        tmp = FP_REVIEW.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
        tmp.replace(FP_REVIEW)
    return {"key": key, "label": label}


@app.get("/api/groups")
def groups():
    """The group-NN-* folders for the home page: title, PDF count, review-app port (8770 + N - 1) and whether it is running, duplicate counts."""
    import socket
    dup: dict[str, int] = defaultdict(int)
    f = ROOT / "duplicate-groups.csv"
    if f.exists():
        seen = set()
        for r in csv.DictReader(f.open(encoding="utf-8")):
            if (r["group"], r["dup_id"]) not in seen:
                seen.add((r["group"], r["dup_id"]))
                dup[r["group"]] += 1
    extracted = {p.name for p in (EXT / "pymupdf").glob("*")} if (EXT / "pymupdf").exists() else set()
    out = []
    for d in sorted(ROOT.glob("group-*")):
        m = re.match(r"group-(\d+)-", d.name)
        if not m or not d.is_dir():
            continue
        n = int(m.group(1))
        title = d.name
        rd = d / "README.md"
        if rd.exists():
            t = rd.read_text(errors="replace").splitlines()[:1]
            title = re.sub(r"^#\s*Group \d+:\s*", "", t[0]) if t else d.name
        fl = d / "files.txt"
        port = 8770 + n - 1
        with socket.socket() as sk:
            sk.settimeout(0.05)
            up = sk.connect_ex(("127.0.0.1", port)) == 0
        out.append({"n": n, "name": d.name, "title": title, "pdfs": len(fl.read_text().split()) if fl.exists() else 0,
                    "port": port, "running": up, "has_review": (d / "src" / "serve_review.py").exists(), "ready": (d / "out" / "qc-base.json").exists(),
                    "review_url": f"/g/{d.name}/src/review.html",
                    "dup_groups": dup.get(d.name, 0), "tables_extracted": d.name in extracted})
    return sorted(out, key=lambda g: g["n"])


DEDUP = ROOT / "dedup"
DECISIONS = DEDUP / "decisions.json"   # reviewer verdicts for the Duplicates page: {"exact/<group>/<id>" or "split/<case>": {verdict, note, at}}


@app.get("/api/dups")
def dups():
    """Duplicate groups for the Duplicates page: exact = duplicate-groups.csv (src/dedup/list_duplicates.py), split = split-table-cases.csv."""
    exact: dict[tuple, dict] = {}
    f = ROOT / "duplicate-groups.csv"
    if f.exists():
        for r in csv.DictReader(f.open(encoding="utf-8")):
            g = exact.setdefault((r["group"], r["dup_id"]), {
                "key": f"exact/{r['group']}/{r['dup_id']}", "group": r["group"], "dup_id": r["dup_id"], "signals": r["signals"],
                "size": int(r["size"]), "canonical": r["canonical"], "members": []})
            g["members"].append({"path": r["path"], "canonical": r["is_canonical"] == "True", "signals": r["member_signals"]})
    split: dict[str, dict] = {}
    f = ROOT / "split-table-cases.csv"
    if f.exists():
        for r in csv.DictReader(f.open(encoding="utf-8")):
            c = split.setdefault(r["case"], {"key": f"split/{r['case']}", "case": int(r["case"]), "table_rows": int(r["table_rows"]), "members": []})
            c["members"].append({"path": r["pdf_path"], "first": int(r["first_page"]), "last": int(r["last_page"]), "pieces": int(r["pieces"])})
    for c in split.values():
        c["whole"] = sum(m["pieces"] == 1 for m in c["members"])
        c["split"] = len(c["members"]) - c["whole"]
    dec = json.loads(DECISIONS.read_text()) if DECISIONS.exists() else {}
    nd_file = DEDUP / "near-dup-pdfs.json"
    nd_groups = json.loads(nd_file.read_text(encoding="utf-8")).get("groups", {}) if nd_file.is_file() else {}
    for g in exact.values():
        if g["key"] in nd_groups:
            g["near_dup"] = nd_groups[g["key"]]
    return {"exact": sorted(exact.values(), key=lambda g: (-g["size"], g["key"])),
            "split": sorted(split.values(), key=lambda c: c["case"]), "decisions": dec}


JUDGE = ROOT / "dedup" / "box-judge"


@app.get("/api/judge")
def judge():
    """Box-judge harness for the #/judge page: offline test results, the test cases, and one run per provider (src/dedup/box_judge.py)."""
    rd = lambda f: json.loads(f.read_text()) if f.exists() else None
    cases = rd(JUDGE / "cases.json") or []
    runs = {r["provider"]: r for r in (json.loads(f.read_text()) for f in sorted(JUDGE.glob("run-*.json")))}
    return {"tests": rd(JUDGE / "tests.json") or [], "runs": runs,
            "cases": [{k: c[k] for k in ("id", "pdf", "kind", "truth", "pieces", "labels")} | {"pages": [b["page"] for b in c["boxes"]]} for c in cases]}


@app.get("/api/judge-image")
def judge_image(id: str, i: int = 0, scale: float = 0.8):
    sys.path.insert(0, str(ROOT / "src" / "dedup"))
    import box_judge
    c = next((c for c in json.loads((JUDGE / "cases.json").read_text()) if c["id"] == id), None)
    if not c or not 0 <= i < len(c["boxes"]):
        raise HTTPException(404)
    return Response(box_judge.render(c, scale, guide=True)[i], media_type="image/png", headers={"Cache-Control": "max-age=600"})


BOX_VERDICTS = DEDUP / "box-verdicts.json"   # per-PDF review of the purple boxes: {"<case>": {"<pdf path>": {verdict: pass|fail, reason, note, at}}}
FAIL_REASONS = ("truncated", "shifted", "oversized", "wrong_table", "missing_piece", "footnote_missing", "other")


@app.get("/api/box-verdicts")
def box_verdicts():
    return json.loads(BOX_VERDICTS.read_text()) if BOX_VERDICTS.exists() else {}


@app.put("/api/box-verdict")
def box_verdict(body: dict = Body(...)):
    case, path, verdict = str(body.get("case", "")), body.get("path", ""), body.get("verdict")
    reason = body.get("reason")
    if not re.fullmatch(r"\d{1,2}", case) or not isinstance(path, str) or not path.startswith("pdfs/") or ".." in path \
            or verdict not in ("pass", "fail", None) or (reason is not None and reason not in FAIL_REASONS):
        raise HTTPException(400)
    with lock:
        data = json.loads(BOX_VERDICTS.read_text()) if BOX_VERDICTS.exists() else {}
        if verdict is None:
            data.get(case, {}).pop(path, None)
        else:
            data.setdefault(case, {})[path] = {"verdict": verdict, "reason": reason if verdict == "fail" else None, "note": str(body.get("note", ""))[:500],
                                               "at": datetime.now().astimezone().isoformat(timespec="seconds")}
        DEDUP.mkdir(exist_ok=True)
        tmp = BOX_VERDICTS.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
        tmp.replace(BOX_VERDICTS)
    return {"ok": True, "reviewed": len(data.get(case, {}))}


SEED = DEDUP / "seed-set.json"
GOLD = DEDUP / "gold-boxes.json"   # human-confirmed boxes: {"<pdf>|<page>": {status, boxes: [{id, bbox, table_bottom?}], engine_boxes, note, at}}
GOLD_STATUS = ("confirmed", "edited", "no_table", "unsure")


@app.get("/api/gold")
def gold():
    """Seed items to label (src/dedup/dedup.py seed-set) with saved gold boxes in PDF points."""
    if not SEED.exists():
        raise HTTPException(404, "run `bin/py src/dedup/dedup.py seed-set` first")
    return {"items": json.loads(SEED.read_text()), "gold": json.loads(GOLD.read_text()) if GOLD.exists() else {}}


@app.put("/api/gold-item")
def gold_item(body: dict = Body(...)):
    pdf, page, status = body.get("pdf", ""), body.get("page"), body.get("status")
    if not isinstance(pdf, str) or not pdf.startswith("pdfs/") or ".." in pdf or not isinstance(page, int) or page < 1 \
            or status not in (*GOLD_STATUS, None):
        raise HTTPException(400)
    boxes = body.get("boxes") or []
    if not isinstance(boxes, list) or len(boxes) > 20:
        raise HTTPException(400)
    clean = []
    for b in boxes:
        bb = b.get("bbox") if isinstance(b, dict) else None
        if not (isinstance(bb, list) and len(bb) == 4 and all(isinstance(v, (int, float)) for v in bb)) or bb[0] >= bb[2] or bb[1] >= bb[3]:
            raise HTTPException(400, "bad box")
        rec = {"id": str(b.get("id", ""))[:20], "bbox": [round(float(v), 2) for v in bb]}
        tb = b.get("table_bottom")
        if tb is not None:
            if not isinstance(tb, (int, float)) or not bb[1] < tb <= bb[3]:
                raise HTTPException(400, "table_bottom must lie inside the box")
            rec["table_bottom"] = round(float(tb), 2)
        clean.append(rec)
    if status == "no_table" and clean:
        raise HTTPException(400, "no_table cannot have boxes")
    key = f"{pdf}|{page}"
    with lock:
        data = json.loads(GOLD.read_text()) if GOLD.exists() else {}
        if status is None:
            data.pop(key, None)
        else:
            data[key] = {"pdf": pdf, "page": page, "status": status, "boxes": clean, "engine_boxes": body.get("engine_boxes") or [],
                         "note": str(body.get("note", ""))[:500], "at": datetime.now().astimezone().isoformat(timespec="seconds")}
        DEDUP.mkdir(exist_ok=True)
        tmp = GOLD.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
        tmp.replace(GOLD)
    return {"ok": True, "count": len(data)}


@app.get("/api/split-boxes")
def split_boxes():
    """Table bounding boxes per case and PDF (src/dedup/split_boxes.py), for the purple boxes on the split-table view."""
    f = DEDUP / "split-boxes.json"
    return Response(f.read_text() if f.exists() else "{}", media_type="application/json")


@app.put("/api/dup-decision")
def dup_decision(body: dict = Body(...)):
    k, verdict = body.get("key", ""), body.get("verdict")
    if not re.match(r"^(exact/[\w.\-]+/\d+|split/\d+)$", k) or verdict not in ("same", "different", "unsure", None):
        raise HTTPException(400)
    with lock:
        data = json.loads(DECISIONS.read_text()) if DECISIONS.exists() else {}
        if verdict is None:
            data.pop(k, None)
        else:
            data[k] = {"verdict": verdict, "note": str(body.get("note", ""))[:500], "at": datetime.now().astimezone().isoformat(timespec="seconds")}
        DEDUP.mkdir(exist_ok=True)
        tmp = DECISIONS.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
        tmp.replace(DECISIONS)
    return {"ok": True, "count": len(data)}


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


@app.get("/api/crop")
def crop(path: str, page: int, x0: float, y0: float, x1: float, y1: float, pw: float, scale: float = 1.8, pad: float = 8, tb: float | None = None):
    """PNG of one rectangle of a page (bbox in the extraction's page units, pw = that page width), for the box review."""
    import pymupdf
    with pymupdf.open(safe_pdf(path)) as d:
        if not 1 <= page <= len(d):
            raise HTTPException(404)
        pg = d[page - 1]
        k = pg.rect.width / pw
        r = (pymupdf.Rect(x0 * k, y0 * k, x1 * k, y1 * k) + (-pad, -pad, pad, pad)) & pg.rect
        if tb is not None and y0 < tb < y1:     # footnote part (below the table's bottom edge): tinted, with a dashed divider
            pg.draw_rect(pymupdf.Rect(x0 * k, tb * k, x1 * k, y1 * k), color=None, fill=(0.49, 0.13, 0.81), fill_opacity=0.12)
            pg.draw_line((x0 * k, tb * k), (x1 * k, tb * k), color=(0.49, 0.13, 0.81), width=1.2, dashes="[4 3] 0")
        png = pg.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=r).tobytes("png")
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
    """Run MinerU on a single cropped table box and stack all detected tables into one grid."""
    import pymupdf
    with _mineru_lock, pymupdf.open(src) as doc, tempfile.TemporaryDirectory() as tmp:
        pg = doc[page - 1]
        r = (pymupdf.Rect(bbox) + (-6, -6, 6, 6)) & pg.rect
        out = pymupdf.open()
        np_ = out.new_page(width=r.width, height=r.height)
        np_.show_pdf_page(np_.rect, doc, page - 1, clip=r)
        f = Path(tmp) / "box.pdf"
        out.save(f)
        tabs = sorted(mineru_tables(f, [1]), key=lambda t: t["bbox"][1])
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


LAYOUT_DATA = ROOT / "layout_data" / "pdf"


@app.post("/api/layout-sample")
def layout_sample(body: dict = Body(...)):
    """Save one page as a sample for later table-detection (layout) models, e.g. Hugging Face fine-tuning:
    layout_data/pdf/<stem>-<hash>.pdf (symlink to the source), <stem>-<hash>-pNNNN.png, and an index.json row
    {source, pdf, page, png, page_size_pt, saved_at}. body: {source, page}."""
    import pymupdf
    source, page = str(body.get("source", "")), int(body.get("page", 0))
    src = safe_pdf(source)
    key = f"{src.stem}-{hashlib.sha1(source.encode()).hexdigest()[:6]}"
    LAYOUT_DATA.mkdir(parents=True, exist_ok=True)
    link = LAYOUT_DATA / f"{key}.pdf"
    if not link.is_symlink() and not link.exists():
        link.symlink_to(src)
    with pymupdf.open(src) as d:
        if not 1 <= page <= len(d):
            raise HTTPException(404, "no such page")
        png = LAYOUT_DATA / f"{key}-p{page:04d}.png"
        pg = d[page - 1]
        png.write_bytes(pg.get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png"))
        size = [round(pg.rect.width, 2), round(pg.rect.height, 2)]
    idx_file = LAYOUT_DATA / "index.json"
    idx = json.loads(idx_file.read_text()) if idx_file.exists() else []
    idx = [r for r in idx if not (r["source"] == source and r["page"] == page)]
    idx.append({"source": source, "pdf": link.name, "page": page, "png": png.name, "page_size_pt": size, "png_scale": 2,
                "saved_at": datetime.now().isoformat(timespec="seconds")})
    tmp = idx_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(idx, indent=1))
    tmp.replace(idx_file)
    return {"png": str(png), "pdf": str(link), "saved": len(idx)}


@app.post("/api/spec-tables")
def spec_tables(body: dict = Body(...)):
    """Write table bounding boxes into <group>/specs/<pdf>.json, in page_specs[page-1]["tables"].
    body: {group, pdf, engine, files: [table file ids of that engine]}; with no files (or engine "all") every table of every engine in the PDF.
    Each box is {table_id, bbox [x0,y0,x1,y1] PDF points from the top-left, page, title, title_in_box, rows, cols, source,
    file, continues_from, continues_to, saved_at}. A table across a page break gets one entry per page. Re-saving a table replaces
    its entries; other tables on the page are kept."""
    group, pdf, engine = str(body.get("group", "")), str(body.get("pdf", "")), body.get("engine")
    want = set(body.get("files") or [])
    if (engine not in ENGINES and engine != "all") or not (NAME.match(group) and NAME.match(pdf)):
        raise HTTPException(400)
    spec_path = ROOT / group / "specs" / f"{pdf}.json"
    if not spec_path.is_file():
        raise HTTPException(404, "no spec file for this PDF")
    engines = [engine] if engine in ENGINES and want else [e for e in ENGINES if (EXT / e / group / pdf / "tables.json").is_file()]
    spec = json.loads(spec_path.read_text())
    pages = spec.get("page_specs") or []
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    entries = []
    for eng in engines:
        folder = EXT / eng / group / pdf
        if not (folder / "tables.json").is_file():
            raise HTTPException(404, f"no {eng} extraction for this PDF")
        ctx = {t["file"]: t.get("context_above") for t in json.loads((folder / "tables.json").read_text())["tables"]}
        for t in logical_tables(eng, folder):
            if want and t["file"] not in want:
                continue
            csv_p = folder / ({"m": "merged", "x": "manual"}.get(t["file"][0], ".")) / f"{t['file']}.csv"
            title, in_box = None, False
            try:
                with csv_p.open(newline="", encoding="utf-8") as f:
                    rows = [[c.strip() for c in r] for r in csv.reader(f)]
                if len(rows) > 1 and sum(1 for c in rows[0] if c) == 1:   # a one-cell first row is the table's own title, e.g. "Details"
                    title, in_box = next(c for c in rows[0] if c), True
            except OSError:
                pass
            if title is None and isinstance(ctx.get(t["file"]), dict):
                title = ctx[t["file"]].get("heading") or None
            n = len(t["boxes"])
            for i, b in enumerate(t["boxes"]):
                entries.append({"table_id": f"{eng}:{t['file']}", "page": b["page"], "bbox": [round(v, 2) for v in b["bbox"]],
                                "origin": "top-left, PDF points", "title": title, "title_in_box": in_box, "rows": t["rows"], "cols": t["cols"],
                                "source": "manual" if t["kind"] == "manual" else eng, "file": t["file"],
                                "continues_from": t["boxes"][i - 1]["page"] if i else None,
                                "continues_to": t["boxes"][i + 1]["page"] if i < n - 1 else None, "saved_at": now})
    if not entries:
        raise HTTPException(404, "no table with a box to save")
    ids = {e["table_id"] for e in entries}
    for ps in pages:
        if ps.get("tables"):   # a whole-document save also clears older entries of those engines (tables deleted since)
            ps["tables"] = [x for x in ps["tables"]
                            if x.get("table_id") not in ids and (want or str(x.get("table_id", "")).split(":")[0] not in engines)]
    for e in entries:
        if not 1 <= e["page"] <= len(pages):
            continue
        pages[e["page"] - 1].setdefault("tables", []).append({k: v for k, v in e.items() if k != "page"})
    with lock:
        tmp = spec_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(spec, indent=1, ensure_ascii=False))
        tmp.replace(spec_path)
    return {"saved": len(entries), "tables": len(ids), "spec": str(spec_path.relative_to(ROOT))}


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


# ---- group review apps, served under /g/<group-folder>/ ----
# Each group's src/serve_review.py (its approvals/flags API and review.html) is started on first use on its old port (8770 + N - 1)
# and proxied here, so everything is reached through this one port. review.html and its scripts call absolute /api/... URLs;
# those are rewritten to /g/<group>/api/... on the way through.
import socket
import subprocess
import time
import httpx

GROUP = re.compile(r"^group-(\d+)-[\w\-]+$")
BACKENDS: dict[str, subprocess.Popen] = {}
HOP = {"content-length", "content-encoding", "transfer-encoding", "connection", "keep-alive"}
API_URL = re.compile(r"""(['"`])/api/""")


def group_port(name: str) -> int:
    return 8770 + int(GROUP.match(name).group(1)) - 1


def port_up(port: int) -> bool:
    with socket.socket() as sk:
        sk.settimeout(0.2)
        return sk.connect_ex(("127.0.0.1", port)) == 0


def ensure_backend(name: str) -> int:
    d = ROOT / name
    if not GROUP.match(name) or not (d / "src" / "serve_review.py").is_file():
        raise HTTPException(404, "unknown group")
    port = group_port(name)
    with lock:
        if port_up(port):
            return port
        if not (d / "out" / "qc-base.json").exists():
            raise HTTPException(503, f"{name} has no out/qc-base.json yet: run `python src/qc.py build` in that folder")
        BACKENDS[name] = subprocess.Popen([sys.executable, "src/serve_review.py", str(port)], cwd=d, start_new_session=True,
                                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(150):
        if port_up(port):
            return port
        if BACKENDS[name].poll() is not None:
            raise HTTPException(502, f"{name} review server exited with code {BACKENDS[name].returncode}")
        time.sleep(0.2)
    raise HTTPException(504, f"{name} review server did not start")


@app.api_route("/g/{name}/{rest:path}", methods=["GET", "POST"])
def group_app(name: str, rest: str, request: Request):
    port = ensure_backend(name)
    url = f"http://127.0.0.1:{port}/{rest}" + (f"?{request.url.query}" if request.url.query else "")
    body = asyncio.run(request.body()) if request.method == "POST" else None
    r = httpx.request(request.method, url, content=body, headers={"Content-Type": request.headers.get("content-type", "application/json")} if body else None, timeout=120)
    headers = {k: v for k, v in r.headers.items() if k.lower() not in HOP}
    ctype = r.headers.get("content-type", "")
    content = r.content
    if "html" in ctype or "javascript" in ctype:
        content = API_URL.sub(lambda m: f"{m.group(1)}/g/{name}/api/", r.text).encode()
    return Response(content, status_code=r.status_code, headers=headers)


import os

TEMPORAL_API = os.environ.get("TEMPORAL_API_URL", "http://localhost:8780")


@app.api_route("/temporal-api/{rest:path}", methods=["GET", "POST"])
def temporal_proxy(rest: str, request: Request):
    url = f"{TEMPORAL_API}/api/{rest}" + (f"?{request.url.query}" if request.url.query else "")
    body = asyncio.run(request.body()) if request.method == "POST" else None
    try:
        r = httpx.request(
            request.method,
            url,
            content=body,
            headers={"Content-Type": request.headers.get("content-type", "application/json")} if body else None,
            timeout=60,
        )
    except httpx.ConnectError:
        raise HTTPException(502, f"Temporal API unreachable at {TEMPORAL_API}")
    headers = {k: v for k, v in r.headers.items() if k.lower() not in HOP}
    return Response(r.content, status_code=r.status_code, headers=headers)


@app.get("/api/chunk-gate-summary")
def chunk_gate_summary():
    """Return dedup/chunk-gate-report.json generated by src/chunk_gate.py / ChunkGateWorkflow."""
    f = DEDUP / "chunk-gate-report.json"
    if not f.is_file():
        return {"available": False}
    return {"available": True, **json.loads(f.read_text(encoding="utf-8"))}


@app.get("/api/chunks")
def chunk_list(group: str = "", q: str = "", only_dups: bool = False, offset: int = 0, limit: int = 40):
    """Paginated, filterable view of dedup/chunks-ready.jsonl (optionally only chunks with collapsed exact duplicates)."""
    f = DEDUP / "chunks-ready.jsonl"
    if not f.is_file():
        return {"total": 0, "items": []}
    ql = q.strip().lower()
    matched = []
    with f.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            if group and rec.get("group") != group:
                continue
            if only_dups and not (rec.get("also_in") or []):
                continue
            if ql and ql not in (rec.get("text", "").lower() + " " + rec.get("pdf", "").lower()):
                continue
            matched.append(rec)
    if only_dups:
        matched.sort(key=lambda r: -len(r.get("also_in") or []))
    return {"total": len(matched), "items": matched[offset : offset + min(limit, 100)]}


@app.get("/api/chunk-quarantine")
def chunk_quarantine(group: str = "", reason: str = "", offset: int = 0, limit: int = 50):
    """Paginated, filterable view of dedup/chunk-gate-quarantine.jsonl with extracted table preview."""
    f = DEDUP / "chunk-gate-quarantine.jsonl"
    if not f.is_file():
        return {"total": 0, "items": []}
    matched = []
    with f.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            if group and rec.get("group") != group:
                continue
            if reason and rec.get("reason") != reason:
                continue
            matched.append(rec)
    page_items = matched[offset : offset + min(limit, 100)]
    for rec in page_items:
        fn = rec.get("file", "")
        sub = {"m": "merged", "x": "manual"}.get(fn[:1], ".")
        mp = EXT / "pymupdf" / rec.get("group", "") / rec.get("pdf", "") / sub / f"{fn}.md"
        rec["md_text"] = mp.read_text(encoding="utf-8", errors="replace")[:2000] if mp.is_file() else ""
    return {"total": len(matched), "items": page_items}


@app.get("/api/resolved-summary")
def resolved_summary():
    """Return dedup/chunks-resolved-report.json generated by src/resolve_chunks.py."""
    f = DEDUP / "chunks-resolved-report.json"
    if not f.is_file():
        return {"available": False}
    return {"available": True, **json.loads(f.read_text(encoding="utf-8"))}


@app.get("/api/resolved-chunks")
def resolved_chunks(group: str = "", q: str = "", only_merged: bool = False, offset: int = 0, limit: int = 30):
    """Paginated, filterable view of dedup/chunks-resolved.jsonl."""
    f = DEDUP / "chunks-resolved.jsonl"
    if not f.is_file():
        return {"total": 0, "items": []}
    ql = q.strip().lower()
    matched = []
    with f.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            if group and rec.get("group") != group:
                continue
            if only_merged and not rec.get("near_dup_merged"):
                continue
            if ql and ql not in (rec.get("text", "").lower() + " " + rec.get("pdf", "").lower()):
                continue
            matched.append(rec)
    return {"total": len(matched), "items": matched[offset : offset + min(limit, 100)]}


@app.post("/api/resolve-chunks")
def run_resolve_chunks(body: dict = Body(default={})):
    """Re-run near-duplicate chunk resolution (src/resolve_chunks.py) without modifying chunks-ready.jsonl."""
    import resolve_chunks

    jaccard = float(body.get("jaccard") or 0.75)
    contain = float(body.get("contain") or 0.85)
    return {"available": True, **resolve_chunks.resolve(DEDUP / "chunks-ready.jsonl", jaccard, contain)}


@app.get("/api/chunk-record")
def chunk_record(store: str = "ready", chunk_id: str = ""):
    """Return the exact JSONL file path, 1-based line number, source paths, and verbatim JSON record for one chunk."""
    fname = "chunks-resolved.jsonl" if store == "resolved" else "chunks-ready.jsonl"
    f = DEDUP / fname
    if not f.is_file() or not chunk_id:
        raise HTTPException(404, "chunk not found")
    with f.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("chunk_id") == chunk_id:
                fn = rec.get("file", "")
                sub = {"m": "merged", "x": "manual"}.get(fn[:1], ".")
                tdir = f"table-extraction/pymupdf/{rec.get('group', '')}/{rec.get('pdf', '')}"
                return {
                    "jsonl_path": str(f),
                    "jsonl_rel": f"dedup/{fname}",
                    "line_number": lineno,
                    "table_md_path": f"{tdir}/{fn}.md" if sub == "." else f"{tdir}/{sub}/{fn}.md",
                    "layout_json_path": f"{tdir}/layout.json",
                    "record": rec,
                }
    raise HTTPException(404, f"chunk_id not found in {fname}")


@app.get("/api/benchmarks")
def benchmarks_summary():
    """Aggregate all table, chunk-gate, near-dup, Tier-1 router, and cost benchmarks for #/benchmarks."""
    from collections import Counter

    rsi_specs = [
        ("v0", "v0 Baseline (offline)", "rsi-eval-v0-offline.json", "BASELINE", "$0"),
        ("v1", "v1 Global hlines+text", "rsi-eval-v1-live.json", "ROLLBACK", "$0"),
        ("v2", "v2 _is_real_table filter", "rsi-eval-v2-live.json", "ACCEPT", "$0"),
        ("v3", "v3 PyMuPDF 2.2 + Layout", "rsi-eval-v3-layout.json", "ACCEPT", "$0"),
        ("v5", "v5 TOC + checklist filters (Student)", "rsi-eval-v5-iter2.json", "ACCEPT", "$0"),
        ("v6", "v6 Closed-border test", "rsi-eval-v6-iter3.json", "ROLLBACK", "$0"),
        ("hybrid", "Hybrid v5 + Vision Teacher", "rsi-eval-hybrid.json", "HYBRID", "$0.056"),
        ("live", "Live Demo Re-run (Student v5)", "rsi-eval-live-demo.json", "LIVE", "$0"),
    ]
    rsi_rows = []
    for key_id, label, fname, decision, cost in rsi_specs:
        p = DEDUP / fname
        if not p.is_file():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        summ = d.get("summary") or {}
        a = summ.get("all") or {}
        dv = summ.get("dev") or {}
        ho = summ.get("holdout") or {}
        rsi_rows.append({
            "id": key_id,
            "label": label,
            "file": fname,
            "decision": decision,
            "cost": cost,
            "at": d.get("at"),
            "precision": a.get("precision", 0),
            "recall": a.get("recall", 0),
            "f1": a.get("f1", 0),
            "exact": a.get("exact_page_rate", 0),
            "dev_f1": dv.get("f1", 0),
            "holdout_f1": ho.get("f1", 0),
            "tp": a.get("tp", 0),
            "fp": a.get("fp", 0),
            "fn": a.get("fn", 0),
            "pages": a.get("pages", 135),
        })

    def rd(name: str):
        p = DEDUP / name
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    budget = rd("rsi-budget.json") or {"spent_usd": 0.0, "calls": 0}
    cache = rd("teacher-cache.json") or {}
    by_model = dict(Counter(k.split("|")[2] for k in cache if len(k.split("|")) >= 3))
    ext_pdfs = len(list((EXT / "pymupdf").glob("*/*/tables.json"))) if (EXT / "pymupdf").exists() else 0

    return {
        "rsi_progression": rsi_rows,
        "chunk_gate": rd("chunk-gate-report.json"),
        "resolved_chunks": rd("chunks-resolved-report.json"),
        "tier1_eval": rd("tier1-eval-report.json"),
        "tier1_eval_set": rd("tier1-eval-set.json"),
        "budget": {**budget, "budget_cap_usd": 100.0, "by_model": by_model, "extracted_pdfs": ext_pdfs},
    }


@app.post("/api/benchmarks/run-rsi")
def run_rsi_benchmark():
    """Run live Student v5 benchmark on the 135-page gold set ($0) and save dedup/rsi-eval-live-demo.json."""
    out_file = DEDUP / "rsi-eval-live-demo.json"
    res = subprocess.run(
        [sys.executable, str(ROOT / "src" / "rsi_eval.py"), "--live", "--out", str(out_file)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if res.returncode != 0:
        raise HTTPException(500, (res.stderr or res.stdout or "rsi_eval failed")[-400:])
    return {"ok": True, "report": json.loads(out_file.read_text(encoding="utf-8"))}


# ---------------------------------------------------------------- PDFs whose extract_pdf activity failed (timeout / pool crash)
FAILED = HERE / "failed-pdfs.json"
FAILED_GROUP = "group-26-provider-directory-single-column-text"
FAILED_DIR = "pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory"


_splits: dict = {}   # document_id -> Popen of "quarantine.py split"


def _failed_entry(r: dict) -> dict:
    import pymupdf
    import quarantine as Q
    doc = r["document_id"]
    rel = f"{FAILED_DIR}/{doc}.pdf"
    folder = EXT / "pymupdf" / FAILED_GROUP / doc
    p = ROOT / rel
    pages = None
    if p.is_file():
        with pymupdf.open(p) as d:
            pages = len(d)
    files = sorted(folder.glob("p[0-9][0-9][0-9][0-9]-t*.md")) if folder.is_dir() else []
    table_pages = sorted({int(f.name[1:5]) for f in files})
    sd = Q.split_dir(rel)
    proc = _splits.get(doc)
    return {**r, "group": FAILED_GROUP, "source": rel, "pages": pages,
            "size_mb": round(p.stat().st_size / 1e6, 1) if p.is_file() else None,
            "finished": (folder / "tables.json").exists(), "partial_tables": len(files), "table_pages": table_pages,
            "quarantined": Q.is_quarantined(rel), "timeout_s": Q.get_timeout(rel) or Q.DEFAULT_TIMEOUT, "split_dir": str(sd.relative_to(ROOT)),
            "split_pages": sum(1 for _ in sd.glob("page-*.pdf")) if sd.is_dir() else 0,
            "splitting": bool(proc and proc.poll() is None),
            "split_error": bool(proc and proc.poll() not in (None, 0))}


@app.get("/api/failed-pdfs")
def failed_pdfs():
    """The PDFs listed in failed-pdfs.json with page counts, quarantine/split state and how much of their extraction exists on disk."""
    return [_failed_entry(r) for r in json.loads(FAILED.read_text())]


def _failed_source(doc: str) -> str:
    if not NAME.match(doc) or doc not in {r["document_id"] for r in json.loads(FAILED.read_text())}:
        raise HTTPException(404)
    return f"{FAILED_DIR}/{doc}.pdf"


@app.put("/api/failed-pdf-quarantine")
def failed_pdf_quarantine(body: dict = Body(...)):
    """{doc, quarantined: bool}: add the PDF to / remove it from quarantine.json (new extraction runs skip quarantined PDFs)."""
    import quarantine as Q
    src = _failed_source(body.get("doc", ""))
    if body.get("quarantined"):
        Q.add(src, "extract_pdf failed")
    else:
        Q.remove(src)
    return {"ok": True, "quarantined": Q.is_quarantined(src)}


@app.put("/api/failed-pdf-timeout")
def failed_pdf_timeout(body: dict = Body(...)):
    """{doc, timeout_s}: per-PDF extract_pdf timeout for the next table run (values <= the 540 s default clear the override)."""
    import quarantine as Q
    src = _failed_source(body.get("doc", ""))
    t = int(body.get("timeout_s") or 0)
    if t < 0 or t > 6 * 3600:
        raise HTTPException(400, "timeout_s must be 0..21600")
    Q.set_timeout(src, t)
    return {"ok": True, "timeout_s": Q.get_timeout(src) or Q.DEFAULT_TIMEOUT}


@app.post("/api/failed-pdf-split")
def failed_pdf_split(body: dict = Body(...)):
    """{doc}: split the PDF into quarantine/<name>/page-NNNN.pdf in a separate process (resumes if pages already exist)."""
    import subprocess
    doc = body.get("doc", "")
    src = _failed_source(doc)
    if (p := _splits.get(doc)) and p.poll() is None:
        return {"ok": True, "already_running": True}
    _splits[doc] = subprocess.Popen([sys.executable, str(ROOT / "src" / "quarantine.py"), "split", src], cwd=ROOT,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"ok": True}


@app.get("/api/failed-pdf-tables")
def failed_pdf_tables(doc: str, page: int):
    """Markdown of the tables the PyMuPDF run already wrote for one page of a failed PDF."""
    if not NAME.match(doc):
        raise HTTPException(400)
    folder = EXT / "pymupdf" / FAILED_GROUP / doc
    return [{"file": f.stem, "md": f.read_text(encoding="utf-8")} for f in sorted(folder.glob(f"p{page:04d}-t*.md"))]


dist = ROOT / "ui" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
