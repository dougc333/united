"""Category 4: Raster scans (537 unique pages) -> 1-shot VLM HTML transcription."""
from __future__ import annotations

import re

from united.llm import OutputTruncated, image_message
from united.types import LMCallable

SCAN_SYSTEM_PROMPT = """Transcribe this scanned healthcare document page into clean HTML.
Rules:
1. Represent any tabular grid using <table>, <thead>, <tbody>, <tr>, <th>, <td>.
2. Represent paragraphs, headings, and footnotes using <h2>, <h3>, <p>, <ul>, <li>.
3. Preserve every number, date, code, dollar amount, and proper name verbatim.
4. Output ONLY HTML — no markdown fences or commentary."""

_FENCE_RE = re.compile(r"^```(?:html)?\s*|\s*```$", re.I)


def extract_scan(page_png: bytes, lm: LMCallable) -> str:
    """Convert a single scanned page PNG to clean HTML via cached `lm`."""
    if not page_png:
        return ""
    messages = [
        {"role": "system", "content": SCAN_SYSTEM_PROMPT},
        image_message("Transcribe all text and tables on this scanned page into HTML.", page_png),
    ]
    try:
        reply = lm(messages)
    except OutputTruncated as exc:
        reply = exc.text
    cleaned = _FENCE_RE.sub("", (reply or "").strip()).strip()
    return cleaned
