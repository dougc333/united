"""One PDF page -> the lines of its list, in reading order, with the print style that tells names from details.

Three designs make up nearly all directory pages. Each is known by where its columns start on the page: specs/*.json.
Free code only: PyMuPDF, no language model.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

import pymupdf

import layouts

pymupdf.TOOLS.mupdf_display_errors(False)

COLUMNS = layouts.COLUMNS                                 # layout -> places where its columns can start (points from the left edge)
REGION = re.compile(r"^([A-Z][a-z]+(?: [A-Z][a-z]+)?) [-–] (\S.*)$")


@dataclass
class Line:
    page: int
    col: int
    y: float
    text: str
    bold: bool = False
    italic: bool = False
    size: float = 0.0
    gap: bool = False          # empty space above it, or first in its column
    heading: str = ""          # "specialty" (grey box), "county" (black box), "state" (white box)
    notes: str = ""            # raised note numbers, such as 3,8,9
    marks: tuple = ()          # symbols, as the words of the legend


@dataclass
class Page:
    num: int
    layout: str = ""
    kind: str = "other"        # list, index or other
    section: str = ""
    state: str = ""
    county: str = ""
    body: tuple = (0, 0, 0, 0)
    lines: list = field(default_factory=list)
    starts: tuple = ()         # where its columns start
    foot: str = ""             # what is printed below the list: the legend and general notes


def spans(page):
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            if l["dir"][0] < .99:                      # the turned tab at the page edge
                continue
            for s in l["spans"]:
                if s["text"].strip():
                    yield s


def is_bold(s):
    return bool(s["flags"] & 16) or "Bold" in s["font"]


def face(s) -> str:
    return s["font"].lower().replace("-", "")


def best_columns(sp, only: str = ""):
    """The layout whose column starts most of the printed lines keep to; indented lines count for less."""
    base = {}
    for s in sp:
        base.setdefault(round(s["origin"][1]), []).append(s["bbox"])
    # only what starts a line: nothing printed just to its left
    xs = [s["bbox"][0] for s in sp if s["size"] >= 5.5
          and not any(b[0] < s["bbox"][0] - 1 and -3 < s["bbox"][0] - b[2] < 12 for b in base[round(s["origin"][1])])]
    best = ("", (), 0.0, 0.0)
    for name, variants in COLUMNS.items():
        if only and name != only:
            continue
        for starts in variants:
            exact = sum(any(-1.5 <= x - c <= 1.5 for c in starts) for x in xs) / max(1, len(xs))
            near = sum(any(-1.5 <= x - c <= 16 for c in starts) for x in xs) / max(1, len(xs))
            if exact + near > best[2] + best[3]:
                best = (name, starts, exact, near)
    return best


def read(doc, num: int, layout: str = "") -> Page:
    """layout: the design of the whole document. Needed for New Jersey, where a page with one column looks like another design."""
    page = doc[num - 1]
    out = Page(num)
    W, H = page.rect.width, page.rect.height
    draws = page.get_cdrawings()
    rules = sorted(d["rect"][1] for d in draws if d["rect"][2] - d["rect"][0] > W * .7 and d["rect"][3] - d["rect"][1] < 2)
    top = next((y for y in rules if y < H * .2), H * .09)
    for high in (s["no_rule_at_top"] for s in layouts.SPECS.values() if "no_rule_at_top" in s):
        if not any(y < H * .2 for y in rules):            # New Jersey county lists: no rule, and the first names stand right below the title
            start = H * high["list_starts_at"]
            early = [s["bbox"] for s in spans(page) if start < s["bbox"][1] < H * .09 and is_bold(s)]
            if early and all(any(abs(b[0] - c) < 1.5 for c in high["names_at"]) for b in early if b[2] - b[0] > 15):
                top = start
    bottom = next((y for y in rules if y > top + 20), H * .95)
    out.body = (0, top, W, bottom)
    sp = [s for s in spans(page) if s["size"] >= 4 and s["bbox"][0] < W * .92]
    head = [s for s in sp if s["bbox"][3] <= top + 1]
    body = [s for s in sp if top - 1 < (s["bbox"][1] + s["bbox"][3]) / 2 < bottom]
    for s in head:
        t = s["text"].strip()
        m = REGION.match(t)
        if m:
            out.state, out.county = m.groups()
        elif not t.isdigit():
            out.section = (out.section + " " + t).strip()
    all_text = " ".join(s["text"] for s in spans(page) if s["bbox"][1] < top)
    leaders = sum(bool(re.search(r"\.{4,}\s*\d*|\w\s*,?\s*\d+(, \d+)+$", s["text"])) for s in body)     # "Chapman, Lindsay G, NP ..... 2907"
    name, starts, exact, near = best_columns(body, layouts.whole_document(layout))
    if leaders >= 15 and leaders > .2 * len(body) or sum(bool(re.search(r"\.{25,}\s*\d+", s["text"])) for s in body) >= 3:      # or a table of contents
        out.layout, out.kind = name, "index"
        return out
    want = layouts.SPECS[name]["recognize"] if name else {"exact": 1, "near": 1}
    if not (exact >= want["exact"] and near >= want["near"]) \
            or sum(bool(re.match(r"1-\d{3}-\d{3}-\d{4}$", s["text"].strip())) for s in body) >= 4:          # Tennessee prints 1-800-805-6989
        starts, few = front_columns(body), few_entries(body, layout)
        if few and not (starts and len(starts) > 1):
            name, starts = layout, few
        elif not starts:
            return out
        else:
            name, top = "front list", 0
            body = [s for s in sp if s["bbox"][3] < H * .95]
            out.body = (0, 0, W, H * .95)
            out.section = " ".join(s["text"].strip() for s in body if s["size"] >= 14 and is_bold(s) and "UHCC" not in s["text"])
            body = [s for s in body if s["size"] < 14]
    out.layout, out.starts = name, starts
    if re.search(r"\bIndex\b", all_text):
        out.kind = "index"
        return out
    out.kind = "list"
    if out.body[3] < H * .95:
        out.foot = foot_text(sp, bottom)
    body = [s for s in body if not NOT_ENTRIES.search(s["text"])]

    boxes, box_of = [], layouts.SHARED["headings"]
    for d in draws:
        r, f = d["rect"], d.get("fill")
        if f and 60 < r[2] - r[0] < 260 and 12 < r[3] - r[1] < 120:
            if min(f) > .97 and d["type"] != "fs":            # a white box counts only with a drawn edge
                continue
            boxes.append((r, box_of["black box" if max(f) < .25 else "white box" if min(f) > .97 else "grey box"]))
    spec = layouts.SPECS[name]
    variant = next((v for v in layouts.VARIANTS if v["variant_of"] == name and any(v["recognize"]["font"] in face(s) and s["text"].strip()[:1] in v["recognize"]["signs"] for s in body)), None)
    pictures = []                                           # there the wheelchair and the clock are small pictures, told apart by their width
    for b in (page.get_image_info() if variant else []):
        x0, y0, x1, y1 = b["bbox"]
        means = next((p["means"] for p in variant["pictures"] if abs(y1 - y0 - p["height"]) < .3 and abs(x1 - x0 - p["width"]) < .3), "")
        if means:
            pictures.append((x0, (y0 + y1) / 2, means))
    cols = [[] for _ in starts]
    for s in body:
        x = s["bbox"][0] + .22 * s["size"] * (len(s["text"]) - len(s["text"].lstrip()))       # some names are stored with spaces in front, which reach into the column before
        cols[max((i for i, c in enumerate(starts) if x >= c - 4), default=0)].append(s)
    for ci, col in enumerate(cols):
        rows: list[list] = []
        for s in sorted((s for s in col if s["size"] >= 5.5), key=lambda s: (s["origin"][1], s["bbox"][0])):
            if rows and abs(rows[-1][0]["origin"][1] - s["origin"][1]) <= 2.5:
                rows[-1].append(s)
            else:
                rows.append([s])
        small = [s for s in col if s["size"] < 5.5]
        prev = None
        for r in rows:
            r.sort(key=lambda s: s["bbox"][0])
            y0, y1 = min(s["bbox"][1] for s in r), max(s["bbox"][3] for s in r)
            mid, xm = (y0 + y1) / 2, (r[0]["bbox"][0] + r[-1]["bbox"][2]) / 2
            kind = next((k for b, k in reversed(boxes) if b[0] - 3 <= xm <= b[2] + 3 and b[1] - 2 <= mid <= b[3] + 2), "")
            notes = ",".join(s["text"].strip(" ,") for s in small if y0 - 2 <= (s["bbox"][1] + s["bbox"][3]) / 2 <= y1)
            marks = tuple(m["means"] for m in spec.get("symbols", ()) if any(m["sign"] in s["text"] and m["font"] in face(s) for s in r))
            words = [s["text"] for s in r]
            if variant:
                left, right = starts[ci] - 4, starts[ci + 1] - 4 if ci + 1 < len(starts) else W
                marks = tuple(w for x, y, w in pictures if left <= x < right and y0 - 1 <= y <= y1 + 1)
                for k, s in enumerate(r):
                    for m in variant["symbols"]:
                        if m["font"] not in face(s):
                            continue
                        alone = rf"(?:^|\s){m['sign']}(?=\s|$)"
                        marks += (m["means"],) * bool(re.search(alone if m.get("stands_alone") else m["sign"], s["text"]))
                        words[k] = re.sub(alone, "", words[k]) if m.get("stands_alone") else ""
            text = re.sub(r"\s+", " ", " ".join(words)).replace(" ,", ",").strip()
            for find, put in spec.get("clean", ()):
                text = re.sub(find, put, text).strip()
            step = r[0]["origin"][1] - prev if prev is not None else 999
            size = r[0]["size"]
            out.lines.append(Line(num, ci, round(y0, 1), text, is_bold(r[0]), "Ital" in r[0]["font"] or bool(r[0]["flags"] & 2),
                                  size, step > size * 1.55, kind, notes, marks))
            prev = r[0]["origin"][1]
    if name == "front list":                                  # "Beatrice, NE" stands over its clinics; the page number is no name
        out.lines = [l for l in out.lines if not re.fullmatch(r"\d+", l.text)]
        for l in out.lines:
            if re.fullmatch(r"(?:\d+ )?[A-Z][A-Za-z.' \-]+, [A-Z]{2}", l.text) and l.bold:
                l.heading, l.text = "county", re.sub(r"^\d+ ", "", l.text)
    if spec["names"]["style"] == "above provider ID":
        mark_names(out.lines)
    return out


CITY_LINE = re.compile(r"^[A-Z][A-Za-z.' \-]+, ?[A-Z]{2},? +\d{5}")
SAMPLE = re.compile(layouts.SHARED["sample_pages"])
NOT_ENTRIES = re.compile("|".join(layouts.SHARED["not_entries"]))


def few_entries(sp, layout: str) -> tuple:
    """A page of a known document with only one or two providers on it: too few lines to vote on the columns, but every NPI or city line keeps to them."""
    sure = [s["bbox"][0] for s in sp if re.match(r"NPI\s*:\s*\d", s["text"].strip()) or CITY_LINE.match(s["text"].strip())]
    if not sure or layout not in COLUMNS or SAMPLE.search(" ".join(s["text"] for s in sp)):
        return ()
    return next((c for c in COLUMNS[layout] if all(any(abs(x - k) <= 1.5 for k in c) for x in sure)), ())


def foot_text(sp, bottom: float) -> str:
    """The legend as printed; a raised note number is written as {3}."""
    low = [s for s in sp if s["bbox"][1] > bottom - 2]
    end = max((s["bbox"][1] for s in low if not s["text"].strip().isdigit()), default=0)                   # the page number stands alone below
    low = [s for s in low if not (s["text"].strip().isdigit() and s["bbox"][1] > end + 4)]
    parts = ["{%s}" % s["text"].strip() if s["size"] < 7 and s["text"].strip().isdigit() else s["text"].strip() for s in low]
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def front_columns(sp) -> tuple:
    """Clinic lists at the front of some directories, without NPIs: bold name, address, city line, phone. Their columns stand where the city lines start."""
    want = layouts.SPECS["front list"]["recognize"]
    text = " ".join(s["text"] for s in sp)
    if re.search(rf"\b{want['never_says']}\b", text):
        return ()
    x = Counter(round(s["bbox"][0]) for s in sp if re.match(r"^[A-Z][A-Za-z.' \-]+, ?[A-Z]{2},? +\d{5}", s["text"].strip()))
    x = [k for k, n in sorted(x.items()) if n >= want["city_lines_per_column"]]
    starts = tuple(k for i, k in enumerate(x) if not i or k - x[i - 1] > 60)
    names = sum(is_bold(s) and any(abs(s["bbox"][0] - k) < 3 for k in starts) for s in sp)
    return starts if starts and names >= want["bold_names"] else ()


def mark_names(lines):
    """There the names are not printed bold: a name is the capital lines between the details of one provider and the next "Provider ID"."""
    def plain(k, col):
        l = lines[k]
        return l.col == col and not l.heading and l.text == l.text.upper() and not re.search(r":|\d{3}-\d{4}|, [A-Z]{2} \d{5}", l.text)

    for i, l in enumerate(lines):
        last = i + 1 == len(lines) or lines[i + 1].col != l.col
        if l.text.startswith("Provider ID"):
            l.bold, k = True, i - 1
        elif last and plain(i, l.col):                         # the ID follows in the next column
            k = i
        else:
            continue
        back = k
        while back >= 0 and back > k - 5 and plain(back, l.col):
            back -= 1
        if l.bold or back >= 0 and lines[back].col == l.col and (lines[back].heading or re.match(r"Ages|Accepting|Not ", lines[back].text)):
            for b in lines[back + 1:k + 1]:
                b.bold = True
