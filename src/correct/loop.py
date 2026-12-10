"""Corrective LLM loop for one PDF page: draft -> check against the page's own text layer -> LLM fixes it from the page image -> repeat.

The check is deterministic (word overlap with the PDF text layer), so the loop has an objective stop and the LLM cannot
quietly invent text: a candidate is only accepted if recall rises and precision does not fall. Pages with no text layer
(scans) cannot be scored; they are marked unverified and run until the model reports it is done."""
from __future__ import annotations

import base64
import json
import os
import re
from collections import Counter
from html.parser import HTMLParser
from typing import Callable

import httpx

# OpenAI-compatible chat endpoint; defaults to Nous Portal. The model must accept image input (text-only models cannot see the page).
MODEL = os.environ.get("CORRECT_MODEL", "deepseek/deepseek-v4.1-flash")
BASE_URL = os.environ.get("CORRECT_BASE_URL", "https://inference-api.nousresearch.com/v1").rstrip("/")
KEY_ENV = os.environ.get("CORRECT_API_KEY_ENV", "NOUS_API_KEY")
MIN_WORDS = 10            # fewer words than this in the text layer = treat the page as unscored
PRECISION_SLACK = 0.02    # a candidate may lose at most this much precision
WORD = re.compile(r"\w+", re.UNICODE)
ALLOWED = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "table", "caption", "thead", "tbody", "tr", "th", "td", "ul", "ol", "li",
           "strong", "em", "br", "div", "span", "sup", "sub"}
VOID = {"br"}
KEEP_ATTRS = {"colspan", "rowspan"}

LLM = Callable[[bytes, str, str, dict], dict]


# ---------------------------------------------------------------- html helpers
class _Clean(HTMLParser):
    """Rebuild HTML keeping only a small tag whitelist (and colspan/rowspan); everything else is dropped, text is kept."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in ALLOWED:
            a = "".join(f' {k}="{int(v)}"' for k, v in attrs if k in KEEP_ATTRS and (v or "").isdigit())
            self.out.append(f"<{tag}{a}>")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in ALLOWED and tag not in VOID:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def sanitize(html: str) -> str:
    p = _Clean()
    p.feed(html)
    p.close()
    return "".join(p.out).strip()


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data):
        self.parts.append(data)


def html_text(html: str) -> str:
    p = _Text()
    p.feed(html)
    return " ".join(p.parts)


# ---------------------------------------------------------------- scoring
def words(text: str) -> Counter:
    return Counter(w.lower() for w in WORD.findall(text))


def score(html: str, ref: Counter) -> dict:
    """Recall = share of the PDF's words present in the draft; precision = share of the draft's words present in the PDF."""
    got = words(html_text(html))
    n_ref, n_got = sum(ref.values()), sum(got.values())
    if n_ref < MIN_WORDS:
        return {"scored": False, "recall": None, "precision": None, "f1": None, "missing": [], "extra": []}
    hit = sum((ref & got).values())
    r, p = hit / n_ref, (hit / n_got if n_got else 0.0)
    f1 = 2 * r * p / (r + p) if r + p else 0.0
    return {"scored": True, "recall": round(r, 4), "precision": round(p, 4), "f1": round(f1, 4),
            "missing": [w for w, _ in (ref - got).most_common(25)], "extra": [w for w, _ in (got - ref).most_common(25)]}


def better(new: dict, best: dict) -> bool:
    return new["f1"] > best["f1"] and new["precision"] >= best["precision"] - PRECISION_SLACK


# ---------------------------------------------------------------- llm
TOOL = {
    "type": "function",
    "function": {
        "name": "submit_correction",
        "description": "Return the corrected HTML for this page.",
        "parameters": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Corrected page as HTML: h1-h6, p, ul/ol/li, table with thead/tbody/tr/th/td (colspan/rowspan allowed)."},
                "changes": {"type": "array", "items": {"type": "string"}, "description": "One short line per fix you made."},
                "done": {"type": "boolean", "description": "True if the draft already matches the page image and needs no further change."},
            },
            "required": ["html", "changes", "done"],
        },
    },
}
PROMPT = (
    "You are correcting the text extraction of ONE PDF page. The page image is attached; the current draft is below "
    "({fmt}). Fix only what the image shows is wrong: wrong reading order, merged or split table cells, missing or "
    "duplicated rows, wrong header cells, headings marked as paragraphs, dropped or garbled words. Never add text that is not "
    "visible on the page, never summarise, keep wording exactly as printed. Return the full corrected page as HTML.\n"
    "{hint}\nDRAFT:\n{draft}"
)


def _json_from(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("model returned neither a tool call nor JSON")
    return json.loads(m.group(0))


def vision_llm(png: bytes, draft: str, fmt: str, fb: dict) -> dict:
    key = os.environ.get(KEY_ENV)
    if not key:
        raise RuntimeError(f"{KEY_ENV} is not set")
    if not MODEL:
        raise RuntimeError("CORRECT_MODEL is not set (pick a vision-capable model)")
    hint = ""
    if fb.get("scored"):
        hint = (f"Automatic check against the PDF text layer: recall {fb['recall']}, precision {fb['precision']}. "
                f"Words in the PDF but missing from the draft: {', '.join(fb['missing']) or 'none'}. "
                f"Words in the draft that are not in the PDF text layer: {', '.join(fb['extra']) or 'none'}.")
    text = PROMPT.format(fmt=fmt, hint=hint, draft=draft) + '\nIf you cannot call the tool, reply with only a JSON object {"html","changes","done"}.'
    body = {"model": MODEL, "max_tokens": 16000, "tools": [TOOL], "tool_choice": {"type": "function", "function": {"name": "submit_correction"}},
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()}},
                {"type": "text", "text": text}]}]}
    r = httpx.post(BASE_URL + "/chat/completions", json=body, timeout=180, headers={"Authorization": f"Bearer {key}"})
    r.raise_for_status()
    j = r.json()
    msg = j["choices"][0]["message"]
    calls = msg.get("tool_calls") or []
    out = json.loads(calls[0]["function"]["arguments"]) if calls else _json_from(msg.get("content"))
    out["usage"] = j.get("usage", {})
    return out


# ---------------------------------------------------------------- page + loop
def page_inputs(pdf_path, page: int, scale: float = 1.6) -> tuple[bytes, str, str]:
    """(png, text-layer text, default draft markdown) for a 1-based page."""
    import pymupdf
    with pymupdf.open(pdf_path) as d:
        if not 1 <= page <= len(d):
            raise IndexError(f"page {page} not in 1..{len(d)}")
        pg = d[page - 1]
        png = pg.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png")
        text = pg.get_text("text")
        try:
            import pymupdf4llm
            draft = pymupdf4llm.to_markdown(d, pages=[page - 1])
        except Exception:  # noqa: BLE001
            draft = text
    return png, text, draft


def has_table(x: str) -> bool:
    return bool(re.search(r"<table", x or "", re.I) or re.search(r"^\s*\|[\s:|-]+\|\s*$", x or "", re.M))


def correct_page(png: bytes, ref_text: str, draft: str, draft_format: str = "markdown", llm: LLM = vision_llm,
                 max_iters: int = 3, target: float = 0.98, prefer_structure: bool = False, keep_html: bool = False) -> dict:
    ref = words(ref_text)
    cur_html = sanitize(draft) if draft_format == "html" else draft
    best = score(cur_html if draft_format == "html" else draft, ref)       # markdown words score fine through the same tokenizer
    best_html = cur_html if draft_format == "html" else None
    fmt = draft_format
    iters: list[dict] = []
    unscored = not best["scored"]
    for i in range(1, max_iters + 1):
        if best["scored"] and best["f1"] >= target:
            iters.append({"iter": i, "stopped": "target reached"})
            break
        try:
            r = llm(png, cur_html, fmt, best)
        except Exception as e:  # noqa: BLE001
            iters.append({"iter": i, "stopped": f"llm error: {e}"})
            break
        cand = sanitize(r.get("html") or "")
        s = score(cand, ref)
        changes = r.get("changes") or []
        accepted = bool(cand) and (better(s, best) if best["scored"] else bool(changes) or best_html is None)
        # Word overlap cannot see table structure: when asked to extract tables, a draft with none may be replaced by a
        # candidate that has one, as long as the words are kept.
        if prefer_structure and bool(cand) and not accepted and not has_table(cur_html) and has_table(cand) and (
                not best["scored"] or (s["scored"] and s["f1"] >= best["f1"] - PRECISION_SLACK)):
            accepted = True
        iters.append({"iter": i, "recall": s["recall"], "precision": s["precision"], "accepted": accepted, "changes": changes,
                      "usage": r.get("usage", {}), "done": bool(r.get("done")), **({"html": cand} if keep_html else {})})
        if not accepted:
            iters[-1]["stopped"] = "no verified improvement; kept the previous version"
            break
        best, best_html, cur_html, fmt = s, cand, cand, "html"
        if r.get("done"):
            iters[-1]["stopped"] = "model reports the draft is correct"
            break
    return {"html": best_html, "draft": draft, "draft_format": draft_format, "score": {k: best[k] for k in ("recall", "precision", "f1", "scored")},
            "verified": not unscored, "improved": best_html is not None and any(x.get("accepted") for x in iters), "iterations": iters}
