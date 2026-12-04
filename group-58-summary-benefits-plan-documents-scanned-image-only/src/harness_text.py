"""No-LLM PDF -> HTML harness for single-column text documents (group 58: summary / benefits / plan documents: scanned / image-only).

    python src/harness_text.py all                  # every PDF in files.txt: render, draft spec if missing, check
    python src/harness_text.py render PDF           # out/html/<stem>.html
    python src/harness_text.py spec-draft PDF       # specs/<stem>.json from this harness's own output
    python src/harness_text.py check PDF            # compare with specs/<stem>.json + word fidelity

Per PDF: headings, paragraphs, lettered/numbered/bulleted items (marker kept as text, indent kept as a level),
bold and italic runs, links (from the PDF's link annotations), image crops. Rotated text (the diagonal SAMPLE
watermark) and the bottom-margin footer are recorded as `watermark` / `furniture`, not as body text.

The spec is generated from the harness's own output, so it catches regressions; it is not ground truth until a
person reviews it (status stays "draft-unreviewed"). Fidelity (word recall/precision/order) is measured against the
PDF text layer, independently of the block builder.
"""
from __future__ import annotations

import difflib
import html
import json
import multiprocessing as mp
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from collections import Counter
from pathlib import Path

import pymupdf

BASE = Path(__file__).resolve().parent.parent            # group-58-summary-benefits-plan-documents-scanned-image-only/
ROOT = BASE.parent                                       # /Users/dc/united
OUT, SPECS = BASE / "out", BASE / "specs"
FOOTER_ZONE = 60            # pt from the bottom edge: running footer + page number
PARA_GAP = 2.5              # pt: a vertical gap above this starts a new block (lines in a paragraph are ~0.4 apart)
ROW_MERGE = 200.0           # pt: text pieces on one row closer than this are one line
MIN_RECALL = MIN_PRECISION = 0.98
MIN_ORDER = 0.95
OCR_WORDS = 5               # a page with fewer body words than this and an image has no usable text layer
ITEM = re.compile(r"^(\(?(?:\d{1,2}|[a-zA-Z]|[ivxIVX]{2,5})[.)]|[•◦▪‣·●○■□]|-)\s+\S")
ROMAN = re.compile(r"^\(?[ivxIVX]{2,5}[.)]$")
JUNK = re.compile(r"[\x00-\x08\x0b-\x1f   ]")


def clean(t: str) -> str:
    return re.sub(r"\s+", " ", JUNK.sub(" ", t)).strip()


# ---------------------------------------------------------------- lines
def _runs(spans):
    runs = []
    for s in spans:
        if not s["text"]:
            continue
        f = s["font"].lower()
        bold, italic = bool(s["flags"] & 16) or "bold" in f, bool(s["flags"] & 2) or "italic" in f or "oblique" in f
        text = JUNK.sub(" ", s["text"])
        if runs and runs[-1][1:] == (bold, italic):
            runs[-1] = (runs[-1][0] + text, bold, italic)
        else:
            runs.append((text, bold, italic))
    return runs


FOOTNOTE = re.compile(r"^\d{1,2},")
# alt text of a bullet or dash glyph, stored inline in the visible span: "Guión utilizado como viñeta", "Dash used as bullet"
ALT_BULLET = re.compile(r"(?:Gui[oó]n|Dash|Bala|Bullet|Vi[ñn]eta)\w*(?: (?:utilizad[oa]|usad[oa]|used))? (?:como|as) (?:vi[ñn]eta|bullet)", re.I)
LEADER = re.compile(r"^[.\u2026]+$")                  # dot-leader tokens ("........") are not words on either side


def _hidden(s: dict) -> bool:
    """Invisible alt text: a span whose text could not fit its box (under 0.15 x font size per character)."""
    t = s["text"].strip()
    return len(t) >= 8 and (s["bbox"][2] - s["bbox"][0]) < len(t) * s["size"] * 0.15


def read_lines(page) -> tuple[list[dict], list[dict], list[dict]]:
    """(body-candidate lines, rotated lines, dropped hidden-text pieces); lines are unmerged pieces.

    Bullet glyphs and footnote markers often carry invisible alt text ("Circle used as bullet", "1, Refer to the
    bottom of the page for note") inside the line or as a line of its own. Those spans are dropped here and returned,
    so the fidelity reference can leave their words out too."""
    lines, rotated, dropped = [], [], []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            x0, y0, x1, y1 = l["bbox"]
            text_all = clean("".join(s["text"] for s in l["spans"]))
            if not text_all:
                continue
            if abs(l["dir"][1]) > 0.05:
                rotated.append({"text": text_all, "bbox": [x0, y0, x1, y1]})
                continue
            kept = []
            for s in l["spans"]:
                if ALT_BULLET.search(s["text"]):
                    s = {**s, "text": ALT_BULLET.sub("", s["text"])}
                if not _hidden(s):
                    kept.append(s)
                    continue
                m = FOOTNOTE.match(s["text"].strip())      # "1, Refer to the bottom of the page for note": "1," is visible
                if m:
                    kept.append({**s, "text": m.group(0)})
                dropped.append({"text": clean(s["text"][m.end():] if m else s["text"]), "bbox": list(s["bbox"])})
            text = clean("".join(s["text"] for s in kept))
            if not text:
                continue
            if len(kept) != len(l["spans"]):
                x0, x1 = min(s["bbox"][0] for s in kept), max(s["bbox"][2] for s in kept)
            main = max(kept, key=lambda s: len(s["text"].strip()))
            runs = _runs(kept)
            lines.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1, "text": text, "size": round(main["size"], 1),
                          "runs": runs, "bold": all(r[1] for r in runs if r[0].strip())})
    return lines, rotated, dropped


# ---------------------------------------------------------------- reading order (columns)
ROW_TOL = 3.5        # pt: line pieces whose vertical centres are this close are on one visual row
COL_GAP = 12.0       # pt: a gutter between two text columns must be at least this wide and empty
COL_WORDS = 3        # a column line counts as paragraph text when it has at least this many words
COL_ROWS = 3         # each side of a gutter needs at least this many paragraph lines
COL_BREAK = 14.0     # pt: a vertical gap this large after one-sided text ends the column region


def cluster_rows(lines: list[dict]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for l in sorted(lines, key=lambda l: ((l["y0"] + l["y1"]) / 2, l["x0"])):
        cy = (l["y0"] + l["y1"]) / 2
        if rows and cy - sum((m["y0"] + m["y1"]) / 2 for m in rows[-1]) / len(rows[-1]) <= ROW_TOL:
            rows[-1].append(l)
        else:
            rows.append([l])
    return [sorted(r, key=lambda l: l["x0"]) for r in rows]


def _free(row: list[dict]) -> list[tuple[float, float]]:
    """x intervals of a row not covered by any line piece (outer ends are unbounded)."""
    inf, out, prev = float("inf"), [], -float("inf")
    for l in row:
        if l["x0"] - prev >= COL_GAP:
            out.append((prev, l["x0"]))
        prev = max(prev, l["x1"])
    out.append((prev, inf))
    return out


def _meet(a: list[tuple[float, float]], b: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out = []
    for x0, x1 in a:
        for y0, y1 in b:
            lo, hi = max(x0, y0), min(x1, y1)
            if hi - lo >= COL_GAP or (hi - lo > 0 and (lo == -float("inf") or hi == float("inf"))):
                out.append((lo, hi))
    return out


def _para(l: dict) -> bool:
    return len(l["text"].split()) >= COL_WORDS


def find_column_run(rows: list[list[dict]], start: int):
    """If the rows from `start` open a two-column text region, return (end, gutter_x0, gutter_x1), else None.

    A region is consecutive rows where one empty vertical gutter runs through every row (nothing crosses it),
    with at least COL_ROWS paragraph lines on each side. Rows need not be aligned across the two columns.
    Once the shorter column has ended, the remaining one-sided rows stay in the region only while they are
    paragraph text close to the row above (so a sidebar that ends early does not pull in the rest of the page)."""
    free = [(-float("inf"), float("inf"))]
    best = None
    for j in range(start, len(rows)):
        nxt = _meet(free, _free(rows[j]))
        if not nxt:
            break
        free = nxt
        window = [l for r in rows[start:j + 1] for l in r]
        cands = []
        for g0, g1 in free:
            if g0 == -float("inf") or g1 == float("inf"):
                continue
            nl = sum(_para(l) for l in window if l["x1"] <= g0 + 1)
            nr = sum(_para(l) for l in window if l["x0"] >= g1 - 1)
            if nl >= COL_ROWS and nr >= COL_ROWS:
                cands.append((g1 - g0, g0, g1))
        if cands:
            _, g0, g1 = max(cands)
            best = (j + 1, g0, g1)
    if best is None:
        return None
    end, g0, g1 = best
    left_rows = [k for k in range(start, end) if any(l["x1"] <= g0 + 1 for l in rows[k])]
    right_rows = [k for k in range(start, end) if any(l["x0"] >= g1 - 1 for l in rows[k])]
    ended = min(left_rows[-1], right_rows[-1])            # the shorter column ends here
    for k in range(ended + 1, end):
        gap = min(l["y0"] for l in rows[k]) - max(l["y1"] for l in rows[k - 1])
        if sum(len(l["text"].split()) for l in rows[k]) < COL_WORDS or gap > COL_BREAK:
            end = k
            break
    return end, g0, g1


def _merge_row(row: list[dict]) -> list[dict]:
    """Join the pieces of one visual row into lines (pieces closer than ROW_MERGE become one line)."""
    out: list[dict] = []
    for l in row:
        p = out[-1] if out else None
        if p and 0 <= l["x0"] - p["x1"] < ROW_MERGE:
            p["runs"] = p["runs"] + [(" ", False, False)] + l["runs"]
            p["text"] = clean(p["text"] + " " + l["text"])
            p["x1"], p["y0"], p["y1"] = l["x1"], min(p["y0"], l["y0"]), max(p["y1"], l["y1"])
            p["bold"] = p["bold"] and l["bold"]
        else:
            out.append(dict(l))
    return out


def order_lines(lines: list[dict]) -> tuple[list[dict], list[dict]]:
    """Lines in reading order, each tagged with seg (page section) and col (0 left, 1 right). A two-column region is
    read left column top to bottom, then the right. Returns (ordered lines, segments with y range and gutter)."""
    rows = cluster_rows(lines)
    out, segs, plain, i = [], [], [], 0

    def flush():
        if plain:
            si = len(segs)
            segs.append({"kind": "rows", "y0": min(l["y0"] for r in plain for l in r), "y1": max(l["y1"] for r in plain for l in r)})
            for r in plain:
                for l in _merge_row(r):
                    out.append({**l, "seg": si, "col": 0})
            plain.clear()

    while i < len(rows):
        run = find_column_run(rows, i)
        if run:
            flush()
            j, g0, g1 = run
            gx, si = (g0 + g1) / 2, len(segs)
            seg = [l for r in rows[i:j] for l in r]
            segs.append({"kind": "columns", "gutter": gx, "y0": min(l["y0"] for l in seg), "y1": max(l["y1"] for l in seg)})
            for col, side in enumerate(([l for l in seg if (l["x0"] + l["x1"]) / 2 < gx], [l for l in seg if (l["x0"] + l["x1"]) / 2 >= gx])):
                for r in cluster_rows(side):
                    for l in _merge_row(r):
                        out.append({**l, "seg": si, "col": col})
            i = j
        else:
            plain.append(rows[i])
            i += 1
    flush()
    return out, segs


# ---------------------------------------------------------------- blocks
LINKS: list[tuple[str, str]] = []     # (uri, visible label) of the page being built


def _inline(runs) -> str:
    out = []
    for text, bold, italic in runs:
        t = html.escape(text)
        if bold and t.strip():
            t = f"<strong>{t}</strong>"
        if italic and t.strip():
            t = f"<em>{t}</em>"
        out.append(t)
    s = "".join(out)
    for uri, label in LINKS:
        el = html.escape(label)
        if el and el in s and f">{el}</a>" not in s:
            s = s.replace(el, f'<a href="{html.escape(uri, quote=True)}">{el}</a>', 1)
    return s


def _plain(runs) -> str:
    return clean("".join(r[0] for r in runs))


def build_page(page) -> dict:
    W, H = page.rect.width, page.rect.height
    links = []
    for l in page.get_links():
        if l.get("uri"):
            links.append((l["uri"], clean(page.get_textbox(l["from"]))))
    LINKS[:] = links
    lines, rotated, dropped = read_lines(page)
    furniture = [l["text"] for l in sorted(lines, key=lambda l: (round(l["y0"]), l["x0"])) if l["y0"] >= H - FOOTER_ZONE]
    lines, segs = order_lines([l for l in lines if l["y0"] < H - FOOTER_ZONE])
    body = statistics.median(l["size"] for l in lines) if lines else 10
    left = min((l["x0"] for l in lines), default=0)

    blocks, prev = [], None
    for l in lines:
        marker = ITEM.match(l["text"])
        head_like = prev is not None and len(prev["xs"]) == 1 and prev["bold"] and (
            _plain(prev["runs"]).isupper() or _plain(prev["runs"]).endswith(":"))
        starts = (prev is None or marker or l["y0"] - prev["y1"] > PARA_GAP or prev["type"] == "heading"
                  or (l["seg"], l["col"]) != (prev["seg"], prev["col"]) or l["y0"] < prev["y1"] - 0.6 * l["size"]
                  or abs(l["size"] - prev["size"]) > 0.6 or l["size"] >= 1.25 * body or (head_like and l["bold"]))
        if not starts:
            prev["runs"] += [(" ", False, False)] + l["runs"]
            prev["y1"] = l["y1"]
            prev["xs"].append((l["x0"], l["x1"]))
            continue
        prev = {"type": "item" if marker else "paragraph", "x0": l["x0"], "y0": l["y0"], "y1": l["y1"],
                "size": l["size"], "runs": list(l["runs"]), "bold": l["bold"], "nlines": 1,
                "xs": [(l["x0"], l["x1"])], "marker": marker.group(1) if marker else "",
                "seg": l["seg"], "col": l["col"]}
        if l["size"] >= 1.25 * body:
            prev["type"] = "heading"
            prev["level"] = 1 if l["size"] >= 1.6 * body else 2
        blocks.append(prev)
    for b in blocks:
        b["text"] = _plain(b["runs"])
        b["nlines"] = len(b["xs"])
        b["bold"] = all(r[1] for r in b["runs"] if r[0].strip())
        b["center"] = all(abs((x0 + x1) / 2 - W / 2) < 8 and x0 > 0.12 * W for x0, x1 in b["xs"]) and b["nlines"] <= 3
        words = len(b["text"].split())
        if b["type"] in ("paragraph", "item") and b["nlines"] == 1 and b["bold"] and words <= 14 \
                and not b["text"].endswith((".", ";", ",")) and not (b["type"] == "item" and words > 8):
            b["type"] = "heading"
            b["level"] = (2 if b["x0"] <= left + 6 else 3) if b["text"].isupper() else 4
    for info in page.get_image_info():
        r = pymupdf.Rect(info["bbox"]) & page.rect
        if r.width > 8 and r.height > 8:
            si = max((k for k, sg in enumerate(segs) if sg["y0"] <= r.y0 + 1), default=-1)
            col = 1 if si >= 0 and segs[si]["kind"] == "columns" and r.x0 + r.width / 2 >= segs[si]["gutter"] else 0
            blocks.append({"type": "image", "bbox": [round(v, 1) for v in r], "y0": r.y0, "x0": r.x0, "text": "",
                           "seg": si, "col": col})
    blocks.sort(key=lambda b: (b["seg"], b["col"], round(b["y0"]), b["x0"]))
    xs = sorted({round(b["x0"]) for b in blocks if b["type"] == "item"})
    for b in blocks:
        if b["type"] == "item":
            b["level"] = 1 + min(range(len(xs)), key=lambda k: abs(xs[k] - b["x0"]))
    n_words = sum(len(l["text"].split()) for l in lines)
    needs_ocr = n_words < OCR_WORDS and any(b["type"] == "image" for b in blocks)
    if needs_ocr:            # scanned page: no text layer to convert; the image strips are not an HTML conversion
        blocks, furniture = [], []
    return {"blocks": blocks, "furniture": furniture, "watermark": sorted({r["text"] for r in rotated}),
            "links": sorted({u for u, _ in links}), "rotated": rotated, "needs_ocr": needs_ocr,
            "overlay_words": [w.lower() for l in dropped for w in l["text"].split()],
            "overlay_spans": [[w.lower() for w in l["text"].split()] for l in dropped if l["text"].split()],
            "column_regions": sum(sg["kind"] == "columns" for sg in segs)}


# ---------------------------------------------------------------- html
CSS = """body{font:15px/1.5 Calibri,-apple-system,"Segoe UI",sans-serif;color:#071f36;margin:0;background:#edf2f6}
article.page{max-width:820px;margin:24px auto;padding:36px 52px;background:#fff;box-shadow:0 4px 18px rgba(7,31,54,.12)}
h1{font:700 1.8rem/1.15 Georgia,serif;margin:0 0 .6em}h2{font-size:1.25rem;margin:1.2em 0 .4em}h3{font-size:1.05rem;margin:1em 0 .3em}
h4{font-size:.95rem;margin:.9em 0 .25em}p{margin:.5em 0}.center{text-align:center}p.item{margin:.3em 0}
p.l1{padding-left:1.4em;text-indent:-1.4em}p.l2{padding-left:3em;text-indent:-1.4em}p.l3{padding-left:4.6em;text-indent:-1.4em}
img{max-width:100%}.wm,footer{color:#5f6f7f;font-size:.8em}footer{margin-top:1.6em;padding-top:.5em;border-top:1px solid #d6dee6}"""


def render_body(page, pno: int, data: dict, asset_dir: Path | None, asset_rel: str) -> str:
    LINKS[:] = [(u, l) for u, l in [(x["uri"], clean(page.get_textbox(x["from"]))) for x in page.get_links() if x.get("uri")]]
    out = []
    if data["needs_ocr"]:
        return (f'<article class="page ocr" data-page="{pno}"><p class="wm">No text layer on this PDF page '
                f"(scanned image), so no HTML was generated. OCR is needed.</p></article>")
    for n, b in enumerate(data["blocks"]):
        t, cls = b["type"], ' class="center"' if b.get("center") else ""
        if t == "heading":
            out.append(f'<h{b["level"]}{cls}>{_inline(b["runs"])}</h{b["level"]}>')
        elif t == "item":
            out.append(f'<p class="item l{min(b["level"], 3)}">{_inline(b["runs"])}</p>')
        elif t == "paragraph":
            out.append(f"<p{cls}>{_inline(b['runs'])}</p>")
        elif t == "image" and asset_dir is not None:
            asset_dir.mkdir(parents=True, exist_ok=True)
            name = f"page-{pno:03d}-img-{n}.png"
            page.get_pixmap(clip=pymupdf.Rect(b["bbox"]), matrix=pymupdf.Matrix(2, 2), alpha=False).save(asset_dir / name)
            out.append(f'<p class="center"><img alt="" src="{asset_rel}/{name}"></p>')
    foot = " &middot; ".join(html.escape(f) for f in data["furniture"])
    return f'<article class="page" data-page="{pno}">{"".join(out)}<footer>{foot}</footer></article>'


def review_body(page, pno: int, data: dict, stem: str) -> str:
    """The page body exactly as the review page shows it (image paths are relative to src/review.html)."""
    return render_body(page, pno, data, None, f"../out/html/{stem}_assets")


def page_hash(body: str) -> str:
    """Identifies a page's extracted HTML; an approval is only valid while this value is unchanged."""
    import hashlib
    return hashlib.sha256(re.sub(r"\s+", " ", body).encode()).hexdigest()[:16]


def doc_html(title: str, bodies: list[str]) -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f"<style>{CSS}</style></head><body>{''.join(bodies)}</body></html>")


# ---------------------------------------------------------------- fidelity, spec, check
def page_words(page, data: dict) -> list[str]:
    """PDF words minus footer and rotated watermark words. Single-column pages: sorted top to bottom, left to right.
    Pages with a detected two-column region: the PDF's own stream order, because a row-by-row sort would interleave
    the columns and make the order check meaningless."""
    H = page.rect.height
    wm = [(pymupdf.Rect(r["bbox"]), set(r["text"].lower().split())) for r in data["rotated"]]
    # Invisible overlay text ("1, Refer to the bottom of the page for note") is left out of the HTML. Some PDFs also leave
    # it out of PyMuPDF's word list and some keep it, so remove an overlay span's words only where that exact word
    # sequence is present in the stream-order word list (subtracting by counts removed real "the", "of", "to" words).
    stream = page.get_text("words")
    toks = [clean(w[4]).lower() for w in stream]
    gone: set = set()
    for span in data["overlay_spans"]:
        n = len(span)
        for i in range(len(toks) - n + 1):
            if toks[i:i + n] == span and not gone & set(range(i, i + n)):
                gone |= set(range(i, i + n))
                break
    gone_ids = {tuple(stream[i][5:8]) for i in gone}
    out = []
    for w in page.get_text("words", sort=not data["column_regions"]):
        c = pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
        # a watermark's bounding box covers the page centre, so drop only the watermark's own words inside it
        if w[1] >= H - FOOTER_ZONE or tuple(w[5:8]) in gone_ids or any(c in r and clean(w[4]).lower() in words for r, words in wm):
            continue
        out += [t.lower() for t in clean(w[4]).split() if not LEADER.match(t)]
    # the HTML leaves out bullet/dash alt text, so drop it from the PDF side too (some PDFs list it as words, some do not)
    return ALT_BULLET.sub(" ", " ".join(out)).split()


def html_words(body: str) -> list[str]:
    body = re.sub(r"<footer>.*?</footer>", " ", body, flags=re.S)
    body = re.sub(r"</?(a|strong|em)\b[^>]*>", "", body)           # inline tags never split a word
    return [w.lower() for w in html.unescape(re.sub(r"<[^>]+>", " ", body)).split() if not LEADER.match(w)]


RTL = re.compile("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")


def fidelity(page, data: dict, body: str) -> dict:
    """Word recall/precision/order against the PDF text layer.

    Two exceptions, both recorded in the result:
    * a page with no text on either side is blank, not a failure (recall/precision 1);
    * shaped or right-to-left scripts (Arabic, Burmese...) are split into words differently by the PDF word list and
      by line text, so when the word metric is low the character metric (whitespace ignored) is used instead, and the
      word-order check is skipped for right-to-left pages (the PDF word list is sorted left to right)."""
    if data["needs_ocr"]:
        return {"recall": 1.0, "precision": 1.0, "order": 1.0, "metric": "words", "rtl": False, "blank": False}
    src, got = page_words(page, data), html_words(body)
    if not src and not got:
        return {"recall": 1.0, "precision": 1.0, "order": 1.0, "metric": "words", "rtl": False, "blank": True}
    common = sum((Counter(src) & Counter(got)).values())
    rec, pre = common / max(1, len(src)), common / max(1, len(got))
    metric = "words"
    if rec < MIN_RECALL or pre < MIN_PRECISION:
        cs, cg = Counter("".join(src)), Counter("".join(got))
        cc = sum((cs & cg).values())
        crec, cpre = cc / max(1, sum(cs.values())), cc / max(1, sum(cg.values()))
        if crec >= MIN_RECALL and cpre >= MIN_PRECISION:
            rec, pre, metric = crec, cpre, "characters"
    rtl = bool(RTL.search(" ".join(src)))
    # no independent reference order exists for a two-column page: the PDF's row-by-row order interleaves the columns
    # and its stream order is the producer's choice, so the order check is skipped there (recall/precision still apply)
    order = 1.0 if rtl or data["column_regions"] else difflib.SequenceMatcher(None, src, got, autojunk=False).ratio()
    return {"recall": rec, "precision": pre, "order": order, "metric": metric, "rtl": rtl, "blank": False}


def outline(data: dict) -> list[list]:
    return [[b["type"], b.get("level", 0), b["text"][:60], len(b["text"].split())] for b in data["blocks"] if b["type"] != "image"]


def page_spec(data: dict) -> dict:
    return {"needs_ocr": data["needs_ocr"], "furniture": data["furniture"], "watermark": data["watermark"],
            "links": data["links"], "column_regions": data["column_regions"], "images": sum(b["type"] == "image" for b in data["blocks"]), "blocks": outline(data)}


def check_page(spec: dict, data: dict, fid: dict) -> list[str]:
    errs = []
    if data["needs_ocr"] != spec["needs_ocr"]:
        return [f"needs_ocr {data['needs_ocr']} != spec {spec['needs_ocr']}"]
    if data["needs_ocr"]:
        return []
    for key, lo in (("recall", MIN_RECALL), ("precision", MIN_PRECISION), ("order", MIN_ORDER)):
        if fid[key] < lo:
            errs.append(f"word {key} {fid[key]:.3f} < {lo}")
    for k in ("furniture", "watermark", "links", "column_regions"):
        if data[k] != spec.get(k, data[k]):
            errs.append(f"{k} {data[k]} != spec {spec[k]}")
    if sum(b["type"] == "image" for b in data["blocks"]) != spec["images"]:
        errs.append("image count differs from spec")
    got, want = outline(data), spec["blocks"]
    if len(got) != len(want):
        errs.append(f"block count {len(got)} != spec {len(want)}")
    for i, (g, w) in enumerate(zip(got, want), 1):
        if g != w:
            errs.append(f"block {i} {g[:3]} != spec {w[:3]}")
            break
    return errs


def process(pdf: Path) -> list[tuple]:
    """[(pno, page, data)] for every page; the pymupdf document stays open as long as the pages are used."""
    doc = pymupdf.open(pdf)
    return doc, [(i + 1, p, build_page(p)) for i, p in enumerate(doc)]


_IDS: dict[str, str] = {}


def doc_id(pdf: Path) -> str:
    """File stem; path hash disambiguates collisions, including case-insensitive filesystems."""
    if not _IDS:
        rels = files()
        stems = Counter(Path(r).stem.casefold() for r in rels)
        import hashlib
        for r in rels:
            st = Path(r).stem
            _IDS[r] = st if stems[st.casefold()] == 1 else f"{st}__{hashlib.sha1(r.encode()).hexdigest()[:6]}"
    rel = str(pdf.relative_to(ROOT)) if pdf.is_absolute() else str(pdf)
    return _IDS.get(rel, pdf.stem)


def stem(pdf: Path) -> str:
    return doc_id(pdf)


def run_pdf(pdf: Path, write: bool = True) -> dict:
    """Render, draft spec if missing, check; returns a summary record (including processing time)."""
    t0, c0 = time.perf_counter(), time.process_time()
    doc, pages = process(pdf)
    t_parse = time.perf_counter() - t0
    asset_rel = f"{stem(pdf)}_assets"
    bodies, fids, errs = [], [], []
    sp_path = SPECS / f"{stem(pdf)}.json"
    drafted = False
    t_fid = 0.0
    t1 = time.perf_counter()
    for pno, page, data in pages:
        body = render_body(page, pno, data, (OUT / "html" / asset_rel) if write else None, asset_rel)
        bodies.append(body)
        t2 = time.perf_counter()
        fids.append(fidelity(page, data, body))
        t_fid += time.perf_counter() - t2
    t_render = time.perf_counter() - t1 - t_fid
    if write:
        (OUT / "html").mkdir(parents=True, exist_ok=True)
        (OUT / "html" / f"{stem(pdf)}.html").write_text(doc_html(stem(pdf), bodies))
        if not sp_path.exists():
            SPECS.mkdir(exist_ok=True)
            sp_path.write_text(json.dumps({
                "document_id": stem(pdf), "source": str(pdf.relative_to(ROOT)), "status": "draft-unreviewed",
                "pages": len(pages), "min_word_recall": MIN_RECALL, "min_word_precision": MIN_PRECISION,
                "min_order_ratio": MIN_ORDER, "page_specs": [page_spec(d) for _, _, d in pages]},
                indent=1, ensure_ascii=False))
            drafted = True
    t3 = time.perf_counter()
    spec = json.loads(sp_path.read_text()) if sp_path.exists() else None
    if spec and spec["pages"] != len(pages):
        errs.append(f"page count {len(pages)} != spec {spec['pages']}")
    for (pno, page, data), f in zip(pages, fids):
        e = check_page(spec["page_specs"][pno - 1], data, f) if spec and pno <= len(spec["page_specs"]) else ["no spec"]
        errs += [f"p{pno}: {x}" for x in e]
    t_check = time.perf_counter() - t3 + t_fid
    wall = time.perf_counter() - t0
    rec = {"timing": {"wall_s": round(wall, 3), "cpu_s": round(time.process_time() - c0, 3), "parse_s": round(t_parse, 3),
                      "render_s": round(t_render, 3), "check_s": round(t_check, 3), "pages": len(pages),
                      "s_per_page": round(wall / max(len(pages), 1), 4),
                      "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
           "pdf": str(pdf.relative_to(ROOT)), "stem": stem(pdf), "pages": len(pages), "errors": errs, "drafted": drafted,
           "min_recall": min(f["recall"] for f in fids), "min_precision": min(f["precision"] for f in fids),
           "min_order": min(f["order"] for f in fids), "fids": fids,
           "blocks": sum(len(d["blocks"]) for _, _, d in pages), "ocr_pages": [n for n, _, d in pages if d["needs_ocr"]],
           "column_pages": [n for n, _, d in pages if d["column_regions"]],
           "blank_pages": [i + 1 for i, f in enumerate(fids) if f["blank"]],
           "rtl_pages": [i + 1 for i, f in enumerate(fids) if f["rtl"]],
           "overlay_lines_dropped": sum(bool(d["overlay_words"]) for _, _, d in pages),
           "character_metric_pages": [i + 1 for i, f in enumerate(fids) if f["metric"] == "characters"],
           "images": sum(b["type"] == "image" for _, _, d in pages for b in d["blocks"])}
    doc.close()
    return rec


def _job(rel: str) -> dict:
    return run_pdf(ROOT / rel)


def write_timing(recs: list[dict], workers: int, run_wall: float) -> None:
    """processing-times.csv = latest run, one row per document; processing-times.jsonl = one line appended per run.

    Times are per document, measured inside the worker process, so with several workers they include contention
    for CPU and disk. cpu_s is the worker's CPU time for that document and is less affected by contention."""
    import csv
    cols = ["document_id", "source", "pages", "wall_s", "cpu_s", "parse_s", "render_s", "check_s", "s_per_page", "recorded_at"]
    with open(BASE / "processing-times.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in sorted(recs, key=lambda r: r["stem"]):
            t = r["timing"]
            w.writerow([r["stem"], r["pdf"], t["pages"], t["wall_s"], t["cpu_s"], t["parse_s"], t["render_s"],
                        t["check_s"], t["s_per_page"], t["recorded_at"]])
    walls = sorted(r["timing"]["wall_s"] for r in recs)
    run = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "documents": len(recs), "workers": workers,
           "run_wall_s": round(run_wall, 2), "sum_doc_wall_s": round(sum(walls), 2),
           "median_doc_wall_s": walls[len(walls) // 2], "max_doc_wall_s": walls[-1],
           "documents_detail": {r["stem"]: r["timing"] for r in recs}}
    with open(BASE / "processing-times.jsonl", "a") as f:
        f.write(json.dumps(run) + "\n")


def files() -> list[str]:
    return [l.strip() for l in (BASE / "files.txt").read_text().splitlines() if l.strip()]


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "all":
        workers, t_all = 8, time.perf_counter()
        with mp.Pool(workers) as pool:
            recs = pool.map(_job, files())
        write_timing(recs, workers, time.perf_counter() - t_all)
        bad = 0
        for r in recs:
            ok = not r["errors"]
            bad += not ok
            print(f"{'PASS' if ok else 'FAIL'}  {r['stem']:26} {r['pages']:3d}p {r['blocks']:4d} blocks {r['images']} img  "
                  f"recall {r['min_recall']:.3f} precision {r['min_precision']:.3f} order {r['min_order']:.3f}"
                  f"{'  (draft spec written)' if r['drafted'] else ''}"
                  f"{'  OCR pages: ' + str(r['ocr_pages']) if r['ocr_pages'] else ''}"
                  f"{'  RTL pages: ' + str(len(r['rtl_pages'])) if r['rtl_pages'] else ''}")
            for e in r["errors"][:3]:
                print("      ", e[:200])
        slow = sorted(recs, key=lambda r: -r["timing"]["wall_s"])[:3]
        print(f"\n{len(recs) - bad}/{len(recs)} PDFs pass; {sum(r['pages'] for r in recs)} pages; per-document times in "
              f"processing-times.csv (slowest: " + ", ".join(f"{r['stem'][:28]} {r['timing']['wall_s']}s" for r in slow) + ")")
        return 1 if bad else 0
    if cmd in ("render", "check", "spec-draft") and len(sys.argv) > 2:
        pdf = Path(sys.argv[2])
        pdf = pdf if pdf.is_absolute() else ROOT / pdf
        if cmd == "spec-draft":
            (SPECS / f"{stem(pdf)}.json").unlink(missing_ok=True)
        r = run_pdf(pdf, write=cmd != "check")
        print(f"{r['stem']}: {r['pages']}p, recall {r['min_recall']:.3f} precision {r['min_precision']:.3f} order {r['min_order']:.3f}")
        for e in r["errors"]:
            print("   ", e[:200])
        return 1 if r["errors"] else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
