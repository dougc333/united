"""Which pages of the review website go to Opus, and which of them get the figure step. Calls no model and changes no answer.

    python opus_plan.py      -> planning/opus_next.csv: the rows of opus_sample_300.csv with figure_step, figure_why and note

A page gets the figure step if its cause is a chart or infographic or colors that carry meaning, or if the answer is "Has a figure",
whether the person pressed "Send to Opus", "Has a figure" or nothing. Pages answered "The draft is fine", "Leave out" or "Provider list" don't go to Opus.
"""
import csv
import importlib.util
import json
from collections import Counter

import pymupdf

from config import HOME, PDFS

FIGURE_CAUSES = {"amount": "chart or infographic", "letters": "label in spaced letters, most have a chart", "colors": "colors carry meaning", "symbols": "symbols carry meaning"}


def site():
    f = next(p for p in (HOME.parent / "opus_review/server.py", HOME.parent / "united/opus_review/server.py") if p.exists())
    spec = importlib.util.spec_from_file_location("review_server", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def figure_step(causes, answer):
    """Why this page gets the figure step, or an empty text."""
    if answer.get("answer") == "figure":
        return "answer: has a figure"
    return next((FIGURE_CAUSES[c] for c in [answer.get("why_hard"), *causes] if c in FIGURE_CAUSES), "")


def docling_figure(m, p):
    """Docling found a picture or chart that isn't just an icon, logo or photo: it holds words or many drawn shapes."""
    f = m.docling_file(p)
    pics = [i["box"] for i in json.loads(f.read_text())["items"] if i["label"] in ("picture", "chart")] if f.exists() else []
    if not pics:
        return ""
    with pymupdf.open(PDFS.parent / p["rel_path"]) as d:
        page = d[p["page"] - 1]
        w, h, words, drawn = page.rect.width, page.rect.height, page.get_text("words"), [x["rect"] for x in page.get_drawings()]
        for b in pics:
            r = pymupdf.Rect(b[0] * w, b[1] * h, b[2] * w, b[3] * h)
            if abs(r) > 0.02 * w * h and (sum(r.contains(pymupdf.Point((x[0] + x[2]) / 2, (x[1] + x[3]) / 2)) for x in words) >= 3 or sum(r.contains(x) for x in drawn) >= 8):
                return "Docling found a chart or picture with words or shapes"
    return ""


def plan():
    m, out, skipped = site(), [], Counter()
    saved, partly, fixed = m.answers(), m.marked("tables_fixed_by_code.csv"), m.marked("fixed_by_code.csv")
    full = {(r["rel_path"], int(r["page"])): r for r in csv.DictReader(open(HOME / "planning/opus_sample_300.csv", encoding="utf-8-sig"))}
    for p in m.pages():
        a, k = saved.get(p["id"], {}), (p["rel_path"], p["page"])
        what = m.decision(a)
        if what not in ("opus", "figure"):
            skipped[what] += 1
            continue
        if k in fixed and not a.get("answer"):
            skipped["fixed by code"] += 1
            continue
        why = figure_step(p["causes"], a) or ("line charts beside a table that code has read" if k in partly else "") or docling_figure(m, p)
        out.append({**full[k], "figure_step": "yes" if why else "", "figure_why": why, "note": a.get("note", "")})
    return out, skipped


if __name__ == "__main__":
    rows, skipped = plan()
    with open(HOME / "planning/opus_next.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    with open(HOME / "planning/opus_next_figures.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(r for r in rows if r["figure_step"])
    print(len(rows), "pages to Opus,", sum(r["figure_step"] == "yes" for r in rows), "with the figure step;", "not to Opus:", dict(skipped), Counter(r["figure_why"] for r in rows))
