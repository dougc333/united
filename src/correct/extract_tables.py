"""Extract tables from a PNG or a single-page PDF with a corrective vision-LLM loop (up to max_loop rounds).

Two kinds of equivalent can be produced:
  text    a text equivalent: clean HTML (h*, p, ul/ol, table with colspan/rowspan) checked word-for-word against a
          reference, the PDF text layer when there is one, otherwise Tesseract OCR of the image.
  visual  a visual equivalent: HTML with a safe subset of inline CSS (borders, shading, alignment, weights, widths).
          Each candidate is rendered back to an image with PyMuPDF and compared with the source, so the loop is
          judged on how the page looks, not only on the words.
The model sees the source image (and, in visual mode, the rendering of its own last attempt) every round. A candidate is
accepted only if it measurably beats the best so far and does not invent text; otherwise the loop stops and keeps the best.
The final HTML is also returned as structured tables (grid with spans expanded, markdown, CSV)."""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import shutil
import subprocess
from html.parser import HTMLParser
from typing import Callable

import httpx

import loop

MODEL, BASE_URL, KEY_ENV = loop.MODEL, loop.BASE_URL, loop.KEY_ENV
OCR_MIN_WORDS = 10
TARGET = {"text": 0.98, "visual": 0.93}
OCR_TARGET = 0.90                       # OCR is a noisy reference, so do not chase a perfect match against it
SIM_MIN_GAIN = 0.002                    # a visual candidate must beat the best similarity by at least this

VISUAL_TAGS = loop.ALLOWED | {"colgroup", "col", "tfoot", "b", "i", "u"}
VISUAL_ATTRS = {"colspan", "rowspan"}
STYLE_OK = {"border", "border-top", "border-bottom", "border-left", "border-right", "border-collapse", "border-color", "border-width", "border-style",
            "background", "background-color", "color", "text-align", "vertical-align", "font-weight", "font-style", "font-size",
            "text-decoration", "width", "height", "padding", "padding-left", "padding-right", "padding-top", "padding-bottom", "line-height"}
SAFE_VALUE = re.compile(r"^[\w\s#%.,()\-]+$")          # no url(), quotes, semicolons or expressions

TextLLM = Callable[[bytes, str, str, dict], dict]
VisualLLM = Callable[[bytes, "bytes | None", str, dict], dict]


# ---------------------------------------------------------------- input
class BadInput(ValueError):
    pass


def ocr_text(png: bytes) -> str:
    """Tesseract OCR of a PNG ('' when tesseract is not installed)."""
    exe = shutil.which("tesseract")
    if not exe:
        return ""
    try:
        r = subprocess.run([exe, "stdin", "stdout", "--psm", "6"], input=png, capture_output=True, timeout=120)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""


def load_input(data: bytes, page: int | None = None, scale: float = 1.6) -> dict:
    """PNG/JPEG/other image or a PDF -> {png, ref_text, reference: 'text-layer'|'ocr'|'none', kind, page, draft}."""
    import pymupdf
    if data[:5] == b"%PDF-":
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")
        except Exception as e:  # noqa: BLE001
            raise BadInput(f"cannot read the PDF: {e}") from e
        with doc:
            if len(doc) > 1 and page is None:
                raise BadInput(f"the PDF has {len(doc)} pages; send a single-page PDF or say which page")
            pno = page or 1
            if not 1 <= pno <= len(doc):
                raise BadInput(f"page {pno} not in 1..{len(doc)}")
            pg = doc[pno - 1]
            png = pg.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png")
            text = pg.get_text("text")
            try:
                import pymupdf4llm
                draft = pymupdf4llm.to_markdown(doc, pages=[pno - 1])
            except Exception:  # noqa: BLE001
                draft = text
        if sum(loop.words(text).values()) >= OCR_MIN_WORDS:
            return {"png": png, "ref_text": text, "reference": "text-layer", "kind": "pdf", "page": pno, "draft": draft}
        o = ocr_text(png)                                   # scanned PDF: no usable text layer
        return {"png": png, "ref_text": o, "reference": "ocr" if sum(loop.words(o).values()) >= OCR_MIN_WORDS else "none",
                "kind": "pdf", "page": pno, "draft": ""}
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im.load()
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, "PNG")
        png = buf.getvalue()
    except Exception as e:  # noqa: BLE001
        raise BadInput("send a PNG/JPEG image or a PDF") from e
    o = ocr_text(png)
    return {"png": png, "ref_text": o, "reference": "ocr" if sum(loop.words(o).values()) >= OCR_MIN_WORDS else "none",
            "kind": "image", "page": 1, "draft": ""}


# ---------------------------------------------------------------- html: visual sanitiser, tables
def _clean_style(style: str) -> str:
    keep = []
    for part in style.split(";"):
        k, _, v = part.partition(":")
        k, v = k.strip().lower(), v.strip()
        if k in STYLE_OK and v and SAFE_VALUE.match(v) and not re.search(r"url|expression|import|javascript|@|\\", v, re.I):
            keep.append(f"{k}:{v}")
    return ";".join(keep)


class _VisualClean(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in VISUAL_TAGS:
            a = ""
            for k, v in attrs:
                if k in VISUAL_ATTRS and (v or "").isdigit():
                    a += f' {k}="{int(v)}"'
                elif k == "style" and (s := _clean_style(v or "")):
                    a += f' style="{s}"'
            self.out.append(f"<{tag}{a}>")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in VISUAL_TAGS and tag not in loop.VOID | {"col"}:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def sanitize_visual(html: str) -> str:
    p = _VisualClean()
    p.feed(html)
    p.close()
    return "".join(p.out).strip()


class _Tables(HTMLParser):
    """Collect every outermost <table> as rows of (text, colspan, rowspan, is_header)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[tuple]]] = []
        self.depth = 0
        self.cell: list | None = None
        self.row: list | None = None
        self.html_start: list[int] = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.depth += 1
            if self.depth == 1:
                self.tables.append([])
        elif self.depth == 1 and tag == "tr":
            self.row = []
            self.tables[-1].append(self.row)
        elif self.depth == 1 and tag in ("td", "th") and self.row is not None:
            a = dict(attrs)
            self.cell = [[], int(a.get("colspan") or 1) if str(a.get("colspan") or "1").isdigit() else 1,
                         int(a.get("rowspan") or 1) if str(a.get("rowspan") or "1").isdigit() else 1, tag == "th"]
        elif tag == "br" and self.cell is not None:
            self.cell[0].append(" ")

    def handle_endtag(self, tag):
        if tag == "table":
            self.depth = max(0, self.depth - 1)
        elif self.depth == 1 and tag in ("td", "th") and self.cell is not None and self.row is not None:
            txt = re.sub(r"\s+", " ", "".join(self.cell[0])).strip()
            self.row.append((txt, max(1, self.cell[1]), max(1, self.cell[2]), self.cell[3]))
            self.cell = None
        elif tag == "tr" and self.depth == 1:
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell[0].append(data)


def _grid(rows: list[list[tuple]]) -> list[list[str]]:
    """Expand colspan/rowspan into a rectangular grid (spanned cells repeat their text)."""
    grid: dict[tuple[int, int], str] = {}
    width = 0
    for r, row in enumerate(rows):
        c = 0
        for text, cs, rs, _ in row:
            while (r, c) in grid:
                c += 1
            for dr in range(rs):
                for dc in range(cs):
                    grid[(r + dr, c + dc)] = text
            c += cs
            width = max(width, c)
    height = max((r for r, _ in grid), default=-1) + 1
    return [[grid.get((r, c), "") for c in range(width)] for r in range(height)]


def tables_from_html(html: str) -> list[dict]:
    p = _Tables()
    p.feed(html)
    p.close()
    out = []
    for i, rows in enumerate(p.tables):
        g = _grid(rows)
        if not g:
            continue
        header_rows = 0
        for row in rows:
            if row and all(c[3] for c in row):
                header_rows += 1
            else:
                break
        header_rows = header_rows or 1
        esc = lambda s: s.replace("|", "\\|")           # noqa: E731
        md = ["| " + " | ".join(esc(c) for c in g[0]) + " |", "| " + " | ".join("---" for _ in g[0]) + " |"]
        md += ["| " + " | ".join(esc(c) for c in r) + " |" for r in g[1:]]
        buf = io.StringIO()
        csv.writer(buf).writerows(g)
        out.append({"index": i, "rows": len(g), "cols": len(g[0]), "header_rows": header_rows, "grid": g, "markdown": "\n".join(md), "csv": buf.getvalue()})
    return out


def tables_from_markdown(md: str) -> list[dict]:
    """Pipe tables in a markdown draft (used when the loop kept the original draft unchanged)."""
    out, block = [], []
    for ln in (md or "").splitlines() + [""]:
        if ln.strip().startswith("|"):
            block.append(ln.strip())
            continue
        if block:
            rows = [[c.strip() for c in re.sub(r"^\||\|$", "", b).split("|")] for b in block if not re.fullmatch(r"\|?[\s:|-]+\|?", b)]
            if rows:
                w = max(len(r) for r in rows)
                g = [r + [""] * (w - len(r)) for r in rows]
                buf = io.StringIO()
                csv.writer(buf).writerows(g)
                out.append({"index": len(out), "rows": len(g), "cols": w, "header_rows": 1, "grid": g,
                            "markdown": "\n".join(block), "csv": buf.getvalue()})
            block = []
    return out


# ---------------------------------------------------------------- visual comparison
def render_html(html: str, size: tuple[float, float], scale: float = 1.6) -> bytes | None:
    """Render candidate HTML to a PNG on a page of the source's size (PyMuPDF Story); None if it cannot be rendered."""
    import pymupdf
    try:
        w, h = size
        mb = pymupdf.Rect(0, 0, w, h)
        where = mb + (w * 0.05, h * 0.04, -w * 0.05, -h * 0.04)
        css = "table{border-collapse:collapse} td,th{padding:2px 4px} body{font-size:9pt;font-family:sans-serif}"
        story = pymupdf.Story(html=f"<html><body>{html}</body></html>", user_css=css)
        buf = io.BytesIO()
        writer = pymupdf.DocumentWriter(buf)
        more, pages = 1, 0
        while more and pages < 1:                        # first page only: the source is one page
            dev = writer.begin_page(mb)
            more, _ = story.place(where)
            story.draw(dev)
            writer.end_page()
            pages += 1
        writer.close()
        with pymupdf.open("pdf", buf.getvalue()) as d:
            return d[0].get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png")
    except Exception:  # noqa: BLE001
        return None


def _ink(png: bytes, grid: tuple[int, int] = (72, 96)):
    import numpy as np
    from PIL import Image, ImageFilter
    im = Image.open(io.BytesIO(png)).convert("L").resize((grid[0] * 4, grid[1] * 4))
    a = 1.0 - np.asarray(im, dtype="float32") / 255.0            # 1 = ink
    a = a.reshape(grid[1], 4, grid[0], 4).mean(axis=(1, 3))        # ink density per cell
    return np.asarray(Image.fromarray((a * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1)), dtype="float32")


def visual_similarity(src_png: bytes, cand_png: bytes | None) -> float:
    """Coarse layout similarity in 0..1: cosine of the blurred ink-density maps (where the text, rules and shading sit)."""
    if not cand_png:
        return 0.0
    import numpy as np
    a, b = _ink(src_png), _ink(cand_png)
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    return round(float((a * b).sum() / (na * nb)), 4) if na and nb else 0.0


# ---------------------------------------------------------------- llm calls (OpenAI-compatible, tool call with JSON fallback)
VISUAL_TOOL = {"type": "function", "function": {
    "name": "submit_visual_html",
    "description": "Return HTML that looks like the page when rendered.",
    "parameters": {"type": "object", "properties": {
        "html": {"type": "string", "description": "Page as HTML. Tables with thead/tbody/tr/th/td, colspan/rowspan, and inline style limited to borders, background, color, text-align, vertical-align, font-weight, font-size, width, padding."},
        "changes": {"type": "array", "items": {"type": "string"}},
        "done": {"type": "boolean", "description": "True when the rendering already matches the source page."}},
        "required": ["html", "changes", "done"]}}}
VISUAL_PROMPT = (
    "Image 1 is the SOURCE page. {second}Produce HTML whose rendering looks like the source: same tables, same row and column structure "
    "(use colspan/rowspan for merged cells), same header shading, borders, alignment, bold and order of content. Keep every word exactly as "
    "printed; never add text that is not on the page. Inline style may only use borders, background, color, text-align, vertical-align, "
    "font-weight, font-size, width and padding.\n{hint}\nCURRENT HTML:\n{draft}")


def _post(images: list[bytes], text: str, tool: dict) -> dict:
    key = os.environ.get(KEY_ENV)
    if not key:
        raise RuntimeError(f"{KEY_ENV} is not set")
    content = [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(im).decode()}} for im in images]
    content.append({"type": "text", "text": text + '\nIf you cannot call the tool, reply with only a JSON object {"html","changes","done"}.'})
    body = {"model": MODEL, "max_tokens": 16000, "tools": [tool], "tool_choice": {"type": "function", "function": {"name": tool["function"]["name"]}},
            "messages": [{"role": "user", "content": content}]}
    r = httpx.post(BASE_URL + "/chat/completions", json=body, timeout=240, headers={"Authorization": f"Bearer {key}"})
    r.raise_for_status()
    j = r.json()
    msg = j["choices"][0]["message"]
    calls = msg.get("tool_calls") or []
    out = json.loads(calls[0]["function"]["arguments"]) if calls else loop._json_from(msg.get("content"))
    out["usage"] = j.get("usage", {})
    return out


def text_llm(png: bytes, draft: str, fmt: str, fb: dict) -> dict:
    return loop.vision_llm(png, draft or "(no draft yet: transcribe every table and all text on the page)", fmt, fb)


def visual_llm(png: bytes, render: bytes | None, draft: str, fb: dict) -> dict:
    hint = ""
    if fb.get("similarity") is not None:
        hint = f"Layout similarity of the current rendering to the source: {fb['similarity']} (1.0 is identical). "
    if fb.get("scored"):
        hint += (f"Word check: recall {fb['recall']}, precision {fb['precision']}. Missing words: {', '.join(fb['missing']) or 'none'}. "
                 f"Words not in the reference: {', '.join(fb['extra']) or 'none'}.")
    second = "Image 2 is how your CURRENT HTML renders; compare it with image 1 and fix the differences. " if render else "There is no HTML yet: build it from the source. "
    text = VISUAL_PROMPT.format(second=second, hint=hint, draft=draft or "(none)")
    return _post([png] + ([render] if render else []), text, VISUAL_TOOL)


# ---------------------------------------------------------------- the loops
def _page_size(png: bytes) -> tuple[float, float]:
    from PIL import Image
    w, h = Image.open(io.BytesIO(png)).size
    return (595.0, 595.0 * h / w) if w else (595.0, 842.0)


def visual_loop(png: bytes, ref_text: str, draft_html: str, llm: VisualLLM, max_loop: int, target: float, keep_html: bool = False) -> dict:
    ref = loop.words(ref_text)
    size = _page_size(png)
    cur = sanitize_visual(draft_html)
    render = render_html(cur, size) if cur else None
    sim = visual_similarity(png, render) if cur else 0.0
    best_sc = loop.score(cur, ref) if cur else {"scored": False, "recall": None, "precision": None, "f1": None, "missing": [], "extra": []}
    best, iters, improved = cur, [], False
    for i in range(1, max_loop + 1):
        if cur and sim >= target:
            iters.append({"iter": i, "stopped": "target reached"})
            break
        fb = dict(best_sc, similarity=sim if cur else None)
        try:
            r = llm(png, render, cur, fb)
        except Exception as e:  # noqa: BLE001
            iters.append({"iter": i, "stopped": f"llm error: {e}"})
            break
        cand = sanitize_visual(r.get("html") or "")
        crender = render_html(cand, size) if cand else None
        csim = visual_similarity(png, crender)
        csc = loop.score(cand, ref) if cand else best_sc
        text_ok = (not best_sc["scored"]) or (not csc["scored"]) or csc["precision"] >= best_sc["precision"] - loop.PRECISION_SLACK
        accepted = bool(cand) and text_ok and (csim > sim + SIM_MIN_GAIN or not cur or (crender is None and csc["scored"] and best_sc["scored"] and csc["f1"] > best_sc["f1"]))
        iters.append({"iter": i, "similarity": csim, "recall": csc["recall"], "precision": csc["precision"], "accepted": accepted,
                      "changes": r.get("changes") or [], "usage": r.get("usage", {}), "done": bool(r.get("done")), **({"html": cand} if keep_html else {})})
        if not accepted:
            iters[-1]["stopped"] = "no verified improvement; kept the previous version"
            break
        best, cur, render, sim, best_sc, improved = cand, cand, crender, csim, csc, True
        if r.get("done"):
            iters[-1]["stopped"] = "model reports the rendering matches"
            break
    return {"html": best or None, "similarity": sim if best else None, "score": {k: best_sc[k] for k in ("recall", "precision", "f1", "scored")},
            "improved": improved, "iterations": iters, "render": render}


def extract(data: bytes, mode: str = "text", max_loop: int = 3, target: float | None = None, page: int | None = None, draft: str | None = None,
            text_model: TextLLM = text_llm, visual_model: VisualLLM = visual_llm, include_render: bool = False,
            keep_html: bool = False, draft_format: str = "markdown") -> dict:
    if mode not in ("text", "visual"):
        raise BadInput("mode must be 'text' or 'visual'")
    inp = load_input(data, page)
    d = inp["draft"] if draft is None else draft
    if mode == "text":
        tgt = target or (OCR_TARGET if inp["reference"] == "ocr" else TARGET["text"])
        has_table = loop.has_table(d)
        # Matching the words is not enough for a table extractor: a draft with no table structure always gets at least one
        # model round, and a candidate that adds the table (keeping the words) is accepted.
        res = loop.correct_page(inp["png"], inp["ref_text"], d, draft_format, text_model, max_loop, tgt if has_table else 2.0, prefer_structure=True, keep_html=keep_html)
        html, extra = res["html"], {"draft_format": res["draft_format"], "verified": res["verified"]}
        out = {"score": res["score"], "improved": res["improved"], "iterations": res["iterations"]}
    else:
        tgt = target or TARGET["visual"]
        res = visual_loop(inp["png"], inp["ref_text"], d if draft is not None else "", visual_model, max_loop, tgt, keep_html)
        html, extra = res["html"], {"similarity": res["similarity"]}
        out = {"score": res["score"], "improved": res["improved"], "iterations": res["iterations"]}
        if include_render and res["render"]:
            extra["render_png_b64"] = base64.b64encode(res["render"]).decode()
    tables = tables_from_html(html) if html else (tables_from_html(d) if draft_format == "html" else tables_from_markdown(d))
    return {"mode": mode, "max_loop": max_loop, "target": tgt, "input": inp["kind"], "page": inp["page"], "reference": inp["reference"],
            "model": MODEL, "html": html, "tables": tables, "table_count": len(tables), **out, **extra}


# ---------------------------------------------------------------- verify an existing HTML against the source page
def _body(html: str) -> str:
    m = re.search(r"<body[^>]*>(.*)</body>", html, re.S | re.I)
    return m.group(1) if m else html


def pdf_table_shapes(data: bytes, page: int | None) -> list[tuple[int, int]]:
    """(rows, cols) of each table PyMuPDF finds on the PDF page: an independent count to compare the HTML's tables with."""
    import pymupdf
    if data[:5] != b"%PDF-":
        return []
    try:
        with pymupdf.open(stream=data, filetype="pdf") as d:
            pg = d[(page or 1) - 1]
            return [(len(t.extract()), max((len(r) for r in t.extract()), default=0)) for t in pg.find_tables().tables]
    except Exception:  # noqa: BLE001
        return []


def verify(data: bytes, html: str, page: int | None = None, min_recall: float = 0.95, min_precision: float = 0.95, min_similarity: float | None = None) -> dict:
    """Compare an HTML (e.g. Docling's) with its source PNG or single PDF page, without any model:
      words   recall/precision/F1 of the HTML text against the PDF text layer (OCR for an image)
      visual  layout similarity between the source image and the HTML rendered back with PyMuPDF (informational unless min_similarity is set:
              Docling HTML does not reproduce the page layout, so it scores 0.3-0.6; use it to judge `visual` mode output)
      tables  tables in the HTML vs tables PyMuPDF finds on the PDF page
    verdict: pass / review (a check failed) / unverified (no reference text).
    min_recall is 0.95, not 0.98: Docling drops page headers and footers on purpose, which costs a few percent of recall on a good page."""
    inp = load_input(data, page)
    clean = sanitize_visual(_body(html))
    sc = loop.score(clean, loop.words(inp["ref_text"])) if inp["reference"] != "none" else {"scored": False, "recall": None, "precision": None, "f1": None, "missing": [], "extra": []}
    render = render_html(clean, _page_size(inp["png"])) if clean else None
    sim = visual_similarity(inp["png"], render)
    ht = tables_from_html(clean)
    pt = pdf_table_shapes(data, inp["page"])
    reasons = []
    if sc["scored"]:
        if sc["recall"] < min_recall:
            reasons.append(f"word recall {sc['recall']} < {min_recall} (words missing from the HTML)")
        if sc["precision"] < min_precision:
            reasons.append(f"word precision {sc['precision']} < {min_precision} (words not on the page)")
    if min_similarity is not None and sim < min_similarity:
        reasons.append(f"layout similarity {sim} < {min_similarity}")
    if not ht:
        reasons.append("HTML has no table")
    if pt and len(ht) != len(pt):
        reasons.append(f"HTML has {len(ht)} table(s), PyMuPDF finds {len(pt)} on the page")
    verdict = "unverified" if not sc["scored"] and not render else ("pass" if not reasons else "review")
    return {"verdict": verdict, "reasons": reasons, "reference": inp["reference"], "page": inp["page"],
            "words": {k: sc[k] for k in ("recall", "precision", "f1", "scored")} | {"missing": sc["missing"][:15], "extra": sc["extra"][:15]},
            "visual": {"similarity": sim, "rendered": render is not None},
            "tables": {"html": [{"rows": t["rows"], "cols": t["cols"]} for t in ht], "pymupdf": [{"rows": r, "cols": c} for r, c in pt]}}
