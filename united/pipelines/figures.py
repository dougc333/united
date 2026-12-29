"""Category 5: KFF / EY Quantitative Figures (pie charts, histograms, bar/line charts).

Bounded 3-attempt HTML <-> Rendered-PNG & annotated-token verification loop
(mirrors CS329Z `pipelines/email_qa.py`'s `HOP_BUDGET = 3` pattern).
"""
from __future__ import annotations

import re

from united.llm import OutputTruncated, image_message
from united.tokenizer import tokenize
from united.types import FigureResult, LMCallable, RenderPngCallable

ATTEMPT_BUDGET = 3

FIGURE_SYSTEM_PROMPT = """Convert this cropped quantitative chart (pie chart, histogram, bar or line chart) into self-contained HTML.
Rules:
1. Include a clear <table><thead>...</thead><tbody>...</tbody></table> capturing every series, category, percentage, dollar value, and footnote annotation shown in the figure.
2. Copy every printed number and label verbatim — do not round or omit small slices/bars.
3. Output ONLY valid HTML (no markdown fences)."""

_FENCE_RE = re.compile(r"^```(?:html)?\s*|\s*```$", re.I)


def _missing_expected_tokens(html_text: str, expected_tokens: list[str]) -> list[str]:
    low_html = (html_text or "").lower()
    present = set(tokenize(html_text))
    missing: list[str] = []
    for raw in expected_tokens:
        clean_raw = raw.strip()
        if not clean_raw:
            continue
        toks = tokenize(clean_raw)
        # Check both exact symbol form (e.g. "42%", "$1,250") and word tokens
        has_symbol = ("%" in clean_raw or "$" in clean_raw) and (clean_raw.lower() not in low_html)
        if has_symbol or any(t not in present for t in toks):
            if clean_raw not in missing:
                missing.append(clean_raw)
    return missing


def extract_figure(
    crop_png: bytes,
    expected_tokens: list[str],
    render_png: RenderPngCallable | None,
    lm: LMCallable,
) -> FigureResult:
    """Convert a cropped KFF/EY figure PNG to verified HTML in up to ATTEMPT_BUDGET turns."""
    if not crop_png:
        return {"html": "", "passed": False, "attempts": 0, "missing_tokens": list(expected_tokens)}

    feedback = ""
    last_html = ""
    missing: list[str] = []

    for attempt in range(1, ATTEMPT_BUDGET + 1):
        prompt = "Convert every series, slice/bar value, and annotation in this chart into an HTML <table>."
        if feedback:
            prompt += f"\n\nPREVIOUS ATTEMPT FAILED VERIFICATION:\n{feedback}\nFix every issue above."

        messages = [
            {"role": "system", "content": FIGURE_SYSTEM_PROMPT},
            image_message(prompt, crop_png),
        ]
        try:
            reply = lm(messages)
        except OutputTruncated as exc:
            reply = exc.text

        candidate = _FENCE_RE.sub("", (reply or "").strip()).strip()
        last_html = candidate

        has_table = "<table" in candidate.lower() and "<tr" in candidate.lower()
        missing = _missing_expected_tokens(candidate, expected_tokens)

        render_ok = True
        render_err = ""
        if render_png is not None and has_table:
            try:
                rendered = render_png(candidate)
                if not rendered or len(rendered) < 64:
                    render_ok = False
                    render_err = "Rendered HTML produced an empty/blank PNG."
            except Exception as exc:
                render_ok = False
                render_err = f"HTML render error: {exc}"

        if has_table and not missing and render_ok:
            return {
                "html": candidate,
                "passed": True,
                "attempts": attempt,
                "missing_tokens": [],
            }

        problems = []
        if not has_table:
            problems.append("Output did not contain a valid HTML <table> with <tr> rows.")
        if missing:
            problems.append(f"Missing annotated values/labels from the source chart: {missing[:20]}")
        if not render_ok:
            problems.append(render_err)
        feedback = "\n".join(f"- {p}" for p in problems)

    return {
        "html": last_html,
        "passed": False,
        "attempts": ATTEMPT_BUDGET,
        "missing_tokens": missing,
    }
