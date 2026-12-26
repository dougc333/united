"""Docling's version as the draft of a hard page that has no real table, if it passes every free check. No model beyond Docling's own, on this computer.

    python docling_draft.py            what would pass, and why the others don't
    python docling_draft.py --save     writes the pages (the old version stays in <page>/before-rule/)

Takes Docling's results from the review website's folder. A page passes only if all of this is true:
    - Docling found no table, and the page's words don't stand in rows and columns of amounts
    - every visible word of the PDF is in Docling's version as often as in the PDF, and nothing more
    - no picture that Docling found holds words, and none is as large as a chart with drawn lines or bars
    - no text jumps back up inside its own column, and no text is read across two columns
    - the same checks as for every other page
"""
import collections
import csv
import difflib
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import unicodedata
from pathlib import Path

import pymupdf

import checks
from config import HOME, PDFS
from page_html import page_html
from read_pymupdf import words_on

OUT = HOME / "out_batch2"
HEAD = {"title": 1, "section_header": 2}
AMOUNT = re.compile(r"^\(?[$€]?\d[\d,.]*%?\)?$|^—$|^N/A$")


def results():
    return next(p for p in (HOME.parent / "opus_review/docling", HOME.parent / "united/opus_review/docling") if p.is_dir())


norm = lambda s: re.sub(r"\s+", "", s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff").replace("ﬃ", "ffi").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("‐", "-").replace("‑", "-").replace("\u00ad", ""))  # noqa: E731


def letters(s):
    """Letters and digits, each counted, and the words: a bullet or a hyphen at a line's end may differ, a word may not."""
    return re.findall(r"[^\W_]+", s.replace("-", "").replace("\u00ad", ""))


def rows_of_amounts(words):
    """Lines in which two or more amounts stand apart from each other, or a label and an amount far apart."""
    lines, n = {}, 0
    for w in words:
        lines.setdefault(round((w[1] + w[3]) / 6), []).append(w)
    for ws in lines.values():
        ws.sort()
        far = [b for a, b in zip(ws, ws[1:]) if b[0] - a[2] > 12 and AMOUNT.match(b[4])]
        n += bool(far)
    return n


def order(items, width):
    """The first text that is read in a wrong place, or an empty text."""
    for a, b in zip(items, items[1:]):
        x = min(a["box"][2], b["box"][2]) - max(a["box"][0], b["box"][0])
        if x > 0.3 * min(a["box"][2] - a["box"][0], b["box"][2] - b["box"][0]) and b["box"][3] < a["box"][1] - 0.005:
            return b["text"][:50]
    done = []
    for b in items:  # nothing may be read after a text that stands below it in the same column
        for a in done:
            x = min(a["box"][2], b["box"][2]) - max(a["box"][0], b["box"][0])
            if x > 0.5 * min(a["box"][2] - a["box"][0], b["box"][2] - b["box"][0]) and b["box"][3] < a["box"][1] - 0.005:
                return b["text"][:50]
        done.append(b)
    return ""


def try_page(rel, page, doc):
    """(blocks or None, reason)"""
    f = results() / f"{doc}--{page}.json"
    if not f.exists():
        return None, "not read by Docling"
    d = json.loads(f.read_text(encoding="utf-8"))
    items = d.get("items") or []
    if not items:
        return None, "Docling found nothing"
    if any(i["label"] in ("table", "document_index", "form", "key_value_region") for i in items):
        return None, "Docling found a table"
    with pymupdf.open(PDFS.parent / rel) as pdf:
        p = pdf[page - 1]
        if p.rotation:
            return None, "turned page"
        words, w, h = words_on(p)[0], p.rect.width, p.rect.height
        drawn = [x["rect"] for x in p.get_drawings()]
        pics = [i for i in items if i["label"] in ("picture", "chart")]
        for i in pics:
            r = pymupdf.Rect(i["box"][0] * w, i["box"][1] * h, i["box"][2] * w, i["box"][3] * h)
            if sum(r.contains(pymupdf.Point((x[0] + x[2]) / 2, (x[1] + x[3]) / 2)) for x in words) > 0 and abs(r) > 0.01 * w * h:
                return None, "words in a picture"
            if abs(r) > 0.03 * w * h and sum(r.contains(x) for x in drawn) > 12:
                return None, "a drawn figure"
    n = rows_of_amounts(words)
    if n >= 3:
        return None, "rows with amounts"
    texts = [i for i in items if i["label"] not in ("picture", "chart") and (i.get("text") or "").strip()]
    folded = lambda t: unicodedata.normalize("NFKC", t)  # noqa: E731  a raised 2 is a 2
    known = " ".join(x[4] for x in words)
    texts = [i for i in texts if not (re.fullmatch(r"\d{1,3}|SAMPLE", i["text"].strip()) and i["text"].strip() not in known.split())]  # a page number or watermark that the reader sets aside
    a, b = collections.Counter(letters(folded(known))), collections.Counter(letters(folded(" ".join((i.get("marker") or "") + " " + i["text"] for i in texts))))
    if norm("".join(sorted("".join(k * v for k, v in a.items())))) != norm("".join(sorted("".join(k * v for k, v in b.items())))):
        return None, f"words differ: missing {list((a - b).elements())[:6]}, more {list((b - a).elements())[:6]}"
    wrong = order([i for i in texts if i["label"] not in ("page_header", "page_footer")], w)
    if wrong:
        return None, f"order: {wrong}"
    for i in texts:  # inside one text the lines must come from top to bottom, too: "18% more likely ... Caregivers are" was read this way
        x0, y0, x1, y1 = i["box"][0] * w - 2, i["box"][1] * h - 2, i["box"][2] * w + 2, i["box"][3] * h + 2
        inside = [x for x in words if x0 <= (x[0] + x[2]) / 2 <= x1 and y0 <= (x[1] + x[3]) / 2 <= y1]
        if len(inside) < 2:
            continue
        high = sorted(x[3] - x[1] for x in inside)[len(inside) // 2]
        lines = []
        for x in sorted(inside, key=lambda x: x[1] + x[3]):
            if lines and (x[1] + x[3]) / 2 - lines[-1][0] < 0.45 * high:
                lines[-1][1].append(x)
            else:
                lines.append([(x[1] + x[3]) / 2, [x]])
        read = "".join(letters(folded(" ".join(x[4] for _, l in lines for x in sorted(l)))))
        if difflib.SequenceMatcher(None, read, "".join(letters(folded(i["text"]))), autojunk=False).ratio() < 0.97:
            return None, f"order: inside {i['text'][:40]}"
    blocks, foot = [], []
    for i in texts:
        box = [round(i["box"][0] * w, 1), round(i["box"][1] * h, 1), round(i["box"][2] * w, 1), round(i["box"][3] * h, 1)]
        t = re.sub(r"\s+", " ", i["text"]).strip()
        x = {"text": t, "box": box, "size": 10, "indent": None}
        if i["label"] in ("page_header", "page_footer"):
            foot.append({"type": "footer", **x})
        elif i["label"] in HEAD:
            blocks.append({"type": "heading", "level": HEAD[i["label"]], **x})
        elif i["label"] == "list_item":
            blocks.append({"type": "item", "level": 1, "marker": i.get("marker") or "•", **x})
        else:
            blocks.append({"type": "paragraph", **x})
    return [{**x, "id": f"b{n}", "from": "Docling"} for n, x in enumerate(blocks + foot, 1)], ""


def main(save):
    hard = list(csv.DictReader(open(HOME / "planning/hard_causes.csv", encoding="utf-8-sig")))
    db = sqlite3.connect(OUT / "run.db")
    status = {(d, p): (s, w) for d, p, s, w in db.execute("select document,page,status,why from pages")}
    why, passed = collections.Counter(), []
    for r in hard:
        doc, n, rel = r["document"], int(r["page"]), r["rel_path"]
        if status[doc, n][0] != "for the model":
            continue
        blocks, reason = try_page(rel, n, doc)
        if reason == "not read by Docling":
            continue
        if blocks:
            f = Path(tempfile.gettempdir()) / "docling_draft.pdf"
            with pymupdf.open(PDFS.parent / rel) as one:
                one.select([n - 1])
                one.save(f, garbage=2)
            res = checks.check(f, page_html(blocks, Path(rel).stem, n), blocks)
            bad = res["fail"] + [f"{k}: {res[k][:4]}" for k in ("missing", "extra", "glued", "misplaced") if [x for x in res[k] if k != "extra" or not re.fullmatch(r"\d{1,2}", x)]]  # a raised note number stuck to its word is one word in the PDF
            if bad:
                blocks, reason = None, "check: " + "; ".join(bad)[:160]
        why[re.split(r"[:]", reason)[0] or "passes"] += 1
        if "-v" in sys.argv and reason:
            print("  ", doc[:60], n, "|", reason[:200])
        if blocks:
            passed.append((rel, n, doc))
            print("passes:", doc[:70], n, "|", r["why_hard"])
            if save:
                into = OUT / doc / f"page-{n:03d}"
                old = into / "before-rule"
                if not old.exists():
                    old.mkdir()
                    for x in ("blocks.json", "page.html", "check.json"):
                        shutil.copyfile(into / x, old / x)
                    (old / "status.txt").write_text("for the model")
                (into / "blocks.json").write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
                (into / "page.html").write_text(page_html(blocks, Path(rel).stem, n), encoding="utf-8")
                (into / "check.json").write_text(json.dumps({"status": "passed by code", "why": [], "rule": "docling", **res}, ensure_ascii=False), encoding="utf-8")
                db.execute("update pages set status='passed by code', why='', tables=0, tables_right=0 where document=? and page=?", (doc, n))
    db.commit()
    if save:
        from run_families import DONE, write
        rows = [x for x in csv.DictReader(open(DONE)) if x["rule"] != "docling" or status[x["document"], int(x["page"])][0] != "for the model"]
        write(rows + [{"rel_path": a, "page": b, "document": c, "rule": "docling"} for a, b, c in passed])
    print(len(passed), "pass;", why.most_common())


if __name__ == "__main__":
    main("--save" in sys.argv)
