"""Reader 1: PyMuPDF. Splits a document into one-page PDFs and turns each page's printed words into blocks.

Heading and footer rules are cut down from geha/coverage_policy_kit/native_extractor.py.
"""
import contextlib
import io
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pymupdf

import symbols

from blocks import BULLETS, box_of, in_reading_order, is_marker, join, paragraphs_of, segments_of, text_of
from config import PICTURE_DPI
from page_html import LEFT, UP

pymupdf.TOOLS.mupdf_display_errors(False)
# Ligatures are spelled out, and a letter with no known meaning shows as \ufffd instead of a made-up one, so garbling is visible.
FLAGS = pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_IGNORE_ACTUALTEXT  # what is printed, not its spoken description ("circle used as bullet")
_RTL = re.compile(r"[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")


_RAISED = str.maketrans("0123456789", "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079")


def split_page(pdf_path, page_no, folder):
    """Write page.pdf and source.png for one page."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(pdf_path) as one:
        one.select([page_no - 1])  # not insert_pdf: that silently loses Symbol-font bullets
        if one[0].rotation:
            one[0].remove_rotation()  # every reader then shares one set of coordinates
        one.save(folder / "page.pdf", garbage=3, deflate=True)
        longest = max(one[0].rect.width, one[0].rect.height)
        one[0].get_pixmap(dpi=min(PICTURE_DPI, int(1560 * 72 / longest)), alpha=False).save(folder / "source.png")


def words_on(page):
    """(upright words, slanted text). Slanted text is a watermark such as SAMPLE, or a sideways label."""
    lines, slanted = {}, {}
    for block in page.get_text("dict", flags=FLAGS)["blocks"]:
        for n, line in enumerate(block.get("lines", [])):
            key = (block["number"], n)
            if abs(line["dir"][0] - 1) > 0.02:
                slanted[key] = "".join(s["text"] for s in line["spans"]).strip()
            else:
                lines[key] = [s for s in line["spans"] if s["text"].strip()]
    # Symbol-font bullets have no known meaning either. They are the one thing worth reading by their raw code.
    raw = page.get_text("dict", flags=FLAGS | pymupdf.TEXT_CID_FOR_UNKNOWN_UNICODE)["blocks"]
    marks = [s for b in raw for l in b.get("lines", []) for s in l["spans"] if s["text"].strip() in BULLETS and s["text"].strip() >= "\ue000"]
    coded = [(s["bbox"], [n for c in s["text"] if (n := symbols.sign(c, s["font"]))]) for b in raw for l in b.get("lines", []) for s in l["spans"] if symbols.family(s["font"])]
    words, turned, unseen = [], _lam_alef(page), hidden(page)
    for w in _with_stops(page):
        key = (w[5], w[6])
        if any(_over({"bbox": h[:4]}, (w[0] + w[2]) / 2, (w[1] + w[3]) / 2) for h in unseen):
            continue
        if key in turned:  # the same letters with each lam-alef put right
            w = (*w[:4], turned[key][:len(w[4])], *w[5:])
            turned[key] = turned[key][len(w[4]):]
        if key in slanted or not (0 <= (w[0] + w[2]) / 2 <= page.rect.width and 0 <= (w[1] + w[3]) / 2 <= page.rect.height):
            continue  # slanted, or printed outside the visible page
        x, y, x0 = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2, w[0]
        spans = lines.get(key, [])
        lost = next((m for m in marks if abs(m["bbox"][1] + m["bbox"][3] - w[1] - w[3]) < w[3] - w[1] and -1 <= x0 - m["bbox"][0] < 60), None)
        if lost and w[4][0] not in BULLETS:
            marks.remove(lost)
            words.append((lost["bbox"][0], w[1], lost["bbox"][0] + 3, w[3], symbols.replace(lost["text"].strip(), [lost], []).strip() or lost["text"].strip(), w[5], w[6], False, lost["size"]))
            x0 = max(x0, lost["bbox"][0] + 4)
        s = next((s for s in spans if _over(s, x, y)), None) or next(iter(spans), None)
        size = s["size"] if s else w[3] - w[1]
        bold = bool(s and (s["flags"] & pymupdf.TEXT_FONT_BOLD or re.search(r"bold|black|heavy", s["font"], re.I)))
        top, bottom = w[1], w[3]
        if s and bottom - top > 1.5 * size:  # some fonts claim to be several lines tall
            top, bottom = s["origin"][1] - 0.9 * size, s["origin"][1] + 0.25 * size
        note = next((s for s in spans if s["flags"] & pymupdf.TEXT_FONT_SUPERSCRIPT and s["text"].strip().isdigit() and _over({"bbox": w[:4]}, (s["bbox"][0] + s["bbox"][2]) / 2, (s["bbox"][1] + s["bbox"][3]) / 2)), None)
        if note and len(w[4]) > len(note["text"].strip()) and w[4].endswith(note["text"].strip()):  # "34.1" is "34." and footnote 1
            w = (*w[:4], w[4][:-len(note["text"].strip())] + note["text"].strip().translate(_RAISED), *w[5:])
        text = unicodedata.normalize("NFKC", w[4]) if re.search(r"[\ufb1d-\ufdff\ufe70-\ufefc]", w[4]) else w[4]
        if re.search(r"[\ufffd\uf000-\uf0ff]", text):
            near = [n for b, signs in coded if "\ufffd" in text and b[0] >= w[0] - 1 and b[2] <= w[2] + 1 and abs(b[1] + b[3] - w[1] - w[3]) < w[3] - w[1] for n in signs]
            text = symbols.replace(text, spans, near if len(near) == text.count("\ufffd") else []).strip() or text
        words.append((x0, top, w[2], bottom, text, w[5], w[6], bold, size))
    seen, kept = set(), []
    for w in words:  # bold faked by printing the same word twice
        key = (w[4], round(w[0] / 2), round(w[1] / 2))
        if key not in seen:
            seen.add(key)
            kept.append(w)
    for i in range(len(kept) - 1, 0, -1):  # "benefi" + "cios": the letter pair fi or fl is one wide sign, and the rest of the word starts inside it
        a, b = kept[i - 1], kept[i]
        if a[5:7] == b[5:7] and re.search(r"(f[fil]|[\ufb00-\ufb04])$", a[4]) and b[4][:1].islower() and a[0] < b[0] < a[2] - 0.05 * a[8]:
            kept[i - 1:i + 1] = [(a[0], a[1], b[2], a[3], a[4] + b[4], *a[5:])]
    kept += _drawn_bullets(page, kept)
    # A lone symbol with no known meaning is a check box or bullet, unless the page is full of them (then its font is broken).
    odd = [i for i, w in enumerate(kept) if re.fullmatch(r"[\ufffd\ue000-\uf8ff]{1,2}", w[4]) and w[4] not in BULLETS]
    if len(odd) <= max(3, 0.08 * len(kept)):
        for i in odd:
            kept[i] = (*kept[i][:4], "\u25aa", *kept[i][5:])
    return kept, [t for t in slanted.values() if t]


def _with_stops(page):
    """The page's words. Some fonts store a full stop as a space and a stop of no width ("classes ."): the word finder loses the
    stop or puts it before the next letters ("a .m"), so the words of those lines are put together here."""
    words = page.get_text("words", flags=FLAGS)
    if not re.search(r"\w [.,;:!?]", page.get_text(flags=FLAGS)):
        return words
    made = {}
    for block in page.get_text("rawdict", flags=FLAGS)["blocks"]:
        for n, line in enumerate(block.get("lines", [])):
            cs = [c for s in line["spans"] for c in s["chars"]]
            stop = lambda i: cs[i]["c"] in ".,;:!?" and cs[i]["bbox"][2] - cs[i]["bbox"][0] < 0.05  # noqa: E731
            drop = {i for i in range(1, len(cs) - 1) if cs[i]["c"] == " " and not cs[i - 1]["c"].isspace() and stop(i + 1)}
            if not drop:
                continue
            out, run = [], []
            for i, c in enumerate([*cs, {"c": " "}]):
                if i in drop:
                    continue
                if not c["c"].isspace():
                    run.append(c)
                elif run:
                    out.append((run[0]["bbox"][0], min(c["bbox"][1] for c in run), run[-1]["bbox"][2], max(c["bbox"][3] for c in run), "".join(c["c"] for c in run), block["number"], n, len(out)))
                    run = []
            made[block["number"], n] = out
    done, out = set(), []
    for w in words:
        if (w[5], w[6]) not in made:
            out.append(w)
        elif (w[5], w[6]) not in done:
            done.add((w[5], w[6]))
            out += made[w[5], w[6]]
    return out


def _drawn_bullets(page, words):
    """Bullets that are small pictures or short thick strokes instead of letters, as words of the line they stand before."""
    pictures = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
    drawn = [pymupdf.Rect(d["rect"]) for d in page.get_drawings()] if len(page.get_cdrawings()) < 3000 else []
    spots = [r for r in pictures if 1 < r.width <= 9 and r.height <= 13] + [r for r in drawn if 1.5 <= r.width <= 6 and r.height <= 6]
    if not spots or len(spots) > 400:
        return []
    around = lambda r: sum(o.x0 < r.x1 + 9 and o.x1 > r.x0 - 9 and o.y0 < r.y1 + 9 and o.y1 > r.y0 - 9 for o in pictures + drawn)  # noqa: E731
    spots = [r for r in spots if around(r) <= 2]  # more than that is an icon, a frame or a table's lines
    first, out = {}, []
    for w in words:
        if (w[5], w[6]) not in first or w[0] < first[w[5], w[6]][0]:
            first[w[5], w[6]] = w
    for w in first.values():
        if not re.search(r"\w", w[4]) or any(o is not w and abs(o[1] + o[3] - w[1] - w[3]) < w[3] - w[1] and w[0] - 40 < o[2] <= w[0] + 1 for o in words):
            continue  # something is printed right before it
        near = [r for r in spots if 3 < w[0] - r.x1 < 30 and w[1] - 1 <= (r.y0 + r.y1) / 2 <= w[3] + 1]
        if near:
            r = near[0]
            out.append((r.x0, w[1], r.x1, w[3], "\u2022", w[5], w[6], False, w[8]))
    left = [round(o[0] / 3) for o in out]
    return [o for o in out if left.count(round(o[0] / 3)) >= 2]  # one alone is more likely an icon


def level_lines(page):
    """(y, x0, x1) of the lines drawn across the page: text above one and text below it are never one paragraph."""
    if len(page.get_cdrawings()) > 3000:
        return []
    return [((r.y0 + r.y1) / 2, r.x0, r.x1) for d in page.get_drawings() for r in [pymupdf.Rect(d["rect"])] if r.height < 2 and r.width > 60]


def _reads_as_words(text):
    """The enrollment kits also print whole pages of plain words in the QR code font. A code has control signs or no words at all."""
    t = text.strip()
    return bool(t) and not re.search(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", t) and bool(re.fullmatch(r"\d{1,2}", t) or re.search(r"[^\W\d_]{2,}", t) and len(re.findall(r"[\w\s]", t)) / len(t) > 0.8)


def hidden(page):
    """(x0, y0, x1, y1, text) of white text on a white ground: in the file, but nobody can see it."""
    pale = [s for b in page.get_text("dict", flags=FLAGS)["blocks"] for l in b.get("lines", []) for s in l["spans"]
            if s["text"].strip() and (min(s["color"] >> 16 & 255, s["color"] >> 8 & 255, s["color"] & 255) > 235 or s.get("alpha", 255) == 0)]
    # The font AllAndNone draws a QR code: its letters are the squares of a picture.
    codes = [(*s["bbox"], s["text"]) for b in page.get_text("dict", flags=FLAGS | pymupdf.TEXT_CID_FOR_UNKNOWN_UNICODE)["blocks"] for l in b.get("lines", []) for s in l["spans"] if "AllAndNone" in s["font"] and not _reads_as_words(s["text"])]
    if not pale:
        return codes
    picture, out = page.get_pixmap(dpi=100, colorspace=pymupdf.csGRAY, alpha=False), []
    gray = picture.samples
    for s in pale:
        box = pymupdf.Rect(s["bbox"]) & page.rect
        x0, y0, x1, y1 = (int(v * 100 / 72) for v in box)
        rows = [gray[y * picture.stride + max(0, x0):y * picture.stride + min(picture.width, x1 + 1)] for y in range(max(0, y0 + 1), min(picture.height, y1))]
        if any(rows) and min(map(min, filter(None, rows))) > 235:
            out.append((*box, s["text"]))
    return out + codes


def _lam_alef(page):
    """{line: its letters without spaces} for lines where the joined sign lam-alef came out as alef-lam.

    It shows as an alef of no width right before a lam of the full width ("الوالية" for "الولاية").
    """
    out = {}
    if not re.search("[\u0627\u0623\u0625\u0622]\u0644", page.get_text(flags=FLAGS)):
        return out
    for block in page.get_text("rawdict", flags=FLAGS)["blocks"]:
        for n, line in enumerate(block.get("lines", [])):
            cs = [c for s in line["spans"] for c in s["chars"] if not c["c"].isspace()]
            text = [c["c"] for c in cs]
            sites = [i for i in range(len(cs) - 1) if text[i] in "\u0627\u0623\u0625\u0622" and text[i + 1] == "\u0644" and cs[i]["bbox"][2] - cs[i]["bbox"][0] < 0.05]
            for i in sites:
                text[i], text[i + 1] = text[i + 1], text[i]
            if sites:
                out[block["number"], n] = "".join(text)
    return out


def _over(s, x, y):
    b = s["bbox"]
    return b[0] - 0.5 <= x <= b[2] + 0.5 and b[1] <= y <= b[3]


def _mirror(words, width):
    """Right-to-left pages are laid out as if flipped, so the same line rules work."""
    return logical([(width - w[2], w[1], width - w[0], *w[3:]) for w in words], flipped=True)


def logical(words, flipped=False):
    """Put the texts of each right-to-left line in the order they are read, from the first position to the last.

    Numbers and Latin words inside such a line run left to right, so their order is turned around again.
    """
    lines = {}
    for w in sorted(words, key=lambda w: w[0]):
        lines.setdefault((w[5], w[6]), []).append(w)
    out = []
    for ws in lines.values():
        rtl = sum(len(w[4]) for w in ws if _RTL.search(w[4])) > 0.5 * sum(len(w[4]) for w in ws)
        if rtl or flipped:
            read = list(ws) if flipped else ws[::-1]
            i = 0
            while i < len(read):
                j = i
                while j < len(read) and not _RTL.search(read[j][4]):
                    j += 1
                read[i:j] = read[i:j][::-1]
                i = max(j, i + 1)
            # In a right-to-left line the full stop after a number is stored before it: ".100" is "100."
            ws = [(*at[:4], re.sub(r"^([.,:;!?])([A-Za-z0-9][^\s]*)(?<![.,:;!?])$", r"\2\1", w[4]), *at[5:]) for at, w in zip(ws, read)]
        out += ws
    return out


def drawn_tables(page, words):
    """Tables drawn with lines that hold real rows and columns."""
    if len(page.get_cdrawings()) > 3000:
        return []
    with contextlib.redirect_stdout(io.StringIO()):
        found = page.find_tables(strategy="lines_strict").tables
    out = []
    for t in found:
        rows = []
        for row in t.rows:
            cells = []
            for j, c in enumerate(row.cells):
                if c is None:  # part of a merged cell: find the one that covers it
                    cells.append(_covered(t.rows, len(rows), j))
                    continue
                inside = [w for w in words if c and c[0] - 1 <= (w[0] + w[2]) / 2 <= c[2] + 1 and c[1] - 1 <= (w[1] + w[3]) / 2 <= c[3] + 1]
                cells.append(_cell(inside))
            rows.append(cells)
        real = lambda c: c and c not in (LEFT, UP)  # noqa: E731
        rows = [r for r in rows if any(real(c) for c in r)]
        keep = [j for j in range(max(map(len, rows), default=0)) if any(j < len(r) and real(r[j]) for r in rows)]
        rows = [[r[j] if j < len(r) else "" for j in keep] for r in rows]
        full = sum(bool(c) for r in rows for c in r)
        if len(rows) >= 2 and len(keep) >= 2 and full >= 4 and full >= 0.4 * len(rows) * len(keep):
            out.append({"type": "table", "rows": rows, "text": "", "box": [round(v, 1) for v in t.bbox], "size": 10})
    return out


def _covered(rows, i, j):
    """LEFT or UP for a grid position with no cell of its own, or "" if nothing covers it."""
    x = [r.cells[j] for r in rows if j < len(r.cells) and r.cells[j]]
    if not x:
        return LEFT if j else ""
    thin = min(x, key=lambda c: c[2] - c[0])
    middle = (thin[0] + thin[2]) / 2
    left = next((c for c in reversed(rows[i].cells[:j]) if c), None)
    if left and left[2] > middle:
        return LEFT
    above = next((r.cells[j] for r in reversed(rows[:i]) if j < len(r.cells) and r.cells[j]), None)
    here = rows[i].bbox
    return UP if above and above[3] > (here[1] + here[3]) / 2 else ""


def figures(page_pdf):
    """Boxes of the pictures on a page that are big enough to say something. Their content is read in phase 3."""
    with pymupdf.open(page_pdf) as doc:
        page = doc[0]
        whole, out = abs(page.rect) or 1, []
        for i in page.get_image_info():
            r = pymupdf.Rect(i["bbox"]) & page.rect
            if 0.04 * whole < abs(r) < 0.85 * whole and not any(r in pymupdf.Rect(o) for o in out):
                out.append([round(v, 1) for v in r])
        return out


def _cell(words):
    text = ""
    for s in segments_of(words) if words else []:
        text = join(text, f"{s['marker']} {s['text']}" if "marker" in s else s["text"])
    return text


def picture_only(page_pdf):
    """True for a scan: a picture covers the page and the text layer holds a stamp or header at most."""
    with pymupdf.open(page_pdf) as doc:
        page = doc[0]
        big = max((abs(pymupdf.Rect(i["bbox"]) & page.rect) for i in page.get_image_info()), default=0) / (abs(page.rect) or 1)
        return big > 0.5 and len(page.get_text("words")) < 60


def read(page_pdf, tables=None):
    """All blocks of a one-page PDF in reading order. tables: use these instead of the drawn ones (read_tables.py)."""
    with pymupdf.open(page_pdf) as doc:
        page = doc[0]
        width, height = page.rect.width, page.rect.height
        words, slanted = words_on(page)
        rtl = sum(bool(_RTL.search(w[4])) for w in words) > 0.5 * max(1, len(words))
        if rtl:
            words = _mirror(words, width)
        else:
            words = logical(words)
        tables = tables if tables is not None else [] if rtl else drawn_tables(page, words)
        inside = lambda w: any(t["box"][0] <= (w[0] + w[2]) / 2 <= t["box"][2] and t["box"][1] <= (w[1] + w[3]) / 2 <= t["box"][3] for t in tables)  # noqa: E731
        segments = segments_of([w for w in words if not inside(w)])
        rules = [] if rtl else level_lines(page)
    blocks = [_block(g) for g in paragraphs_of(segments, rules)] + tables
    label(blocks, height)
    body = [b for b in blocks if b["type"] != "footer"]
    foot = [b for b in blocks if b["type"] == "footer"]
    blocks = in_reading_order(body) + in_reading_order(foot)
    list_levels(blocks)
    if rtl:
        for b in blocks:
            b["box"] = [round(width - b["box"][2], 1), b["box"][1], round(width - b["box"][0], 1), b["box"][3]]
    if slanted:
        blocks.append({"type": "watermark", "text": " ".join(slanted), "box": None, "size": 0})
    return number(blocks)


def _block(group):
    first = group[0]
    b = {"type": "paragraph", "text": text_of(group), "box": box_of(group), "size": first["size"], "bold": all(s["bold"] for s in group), "lines": len(group)}
    if "marker" in first and re.search(r"\w", b["text"]):
        b.update(type="item", marker=first["marker"], indent=round(first["mark_left"]))
    elif "marker" in first:
        b["text"] = f"{first['marker']} {b['text']}"
    return b


def label(blocks, height):
    """Decide headings, footers and list levels from size, weight and place."""
    sizes = Counter()
    for b in blocks:
        if b["type"] in ("paragraph", "item"):
            sizes[round(b["size"])] += len(b["text"])
    body = sizes.most_common(1)[0][0] if sizes else 10
    for b in blocks:
        if b["type"] == "table":
            continue
        top, bottom = b["box"][1], b["box"][3]
        short = len(b["text"]) <= 160 and b["lines"] <= 4 and re.search(r"[^\W\d_]", b["text"])
        big = b["size"] >= 1.15 * body
        code = re.fullmatch(r"\d{1,4}|(page|p[aá]gina)\s*\d+.{0,12}|[A-Z0-9][A-Z0-9_.\-]{7,}", b["text"], re.I) and re.search(r"\d|_", b["text"])
        if (top > (0.87 if code else 0.915) * height or bottom < 0.06 * height) and b["size"] <= 1.1 * body and len(b["text"]) < 400 and not _runs_on(b, blocks, height):
            b["type"] = "footer"
        elif b["type"] == "item" and is_marker(b["marker"]) and b["marker"][:1].isalnum() and b["bold"] and short and big:
            b.update(type="heading", text=f"{b['marker']} {b['text']}")
        elif b["type"] == "paragraph" and short and re.match(r"(SECTION|ARTICLE|PART|CHAPTER) [\dIVX]+\b", b["text"]):
            b["type"] = "heading"
        elif b["type"] == "paragraph" and short and (big or b["bold"]) and not re.search(r"[.,;]$|^\S+\.(com|org|gov|net|htm|html)\S*$", b["text"]):
            b["type"] = "heading"


def _runs_on(b, blocks, height):
    """The page's text starts or ends inside the margin: the next text stands a normal line away, at the same edge and size."""
    if not re.search(r"[^\W\d_]{2}", b["text"]) or re.search(r"^\S*\d\S*( \S{1,3})?$|\u00a9", b["text"]):
        return False
    left = lambda o: o.get("indent", o["box"][0])  # noqa: E731
    top = b["box"][3] < 0.1 * height
    for o in blocks:
        if o is b or o["type"] in ("table", "footer") or abs(o["size"] - b["size"]) > 0.3 or abs(left(o) - left(b)) > 3 or o["type"] == "item" and b["type"] != "item":
            continue
        gap = o["box"][1] - b["box"][3] if top else b["box"][1] - o["box"][3]
        if -0.3 * b["size"] <= gap < (1.0 if b["type"] == "item" else 0.45) * b["size"] and (b["type"] == "item" or o["lines"] >= 2 and not top and not re.search(r"[.!?:]$", o["text"])):
            return True
    return False


def list_levels(blocks):
    """Indents counted from the outermost item since the last heading. Needs blocks in reading order."""
    run = []
    for b in [*blocks, {"type": "heading"}]:
        beside = b["type"] == "item" and run and b.get("column") != run[-1].get("column")  # the next of several lists printed side by side
        if beside or b["type"] in ("heading", "table"):
            indents = sorted({i["indent"] for i in run})
            steps = [x for i, x in enumerate(indents) if not i or x - indents[i - 1] > 6]
            for i in run:
                i["level"] = min(4, sum(i["indent"] >= x - 6 for x in steps))
            run = []
        if b["type"] == "item":
            run.append(b)


def number(blocks):
    for i, b in enumerate(blocks, 1):
        b["id"] = f"b{i}"
    return blocks
