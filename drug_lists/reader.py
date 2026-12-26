"""One PDF page of a drug list -> its rows. Free code only: PyMuPDF geometry, no language model.

Two designs hold nearly all pages:
  grid   a table with drawn lines (one table, or two side by side); a drawn line ends every row
  lists  "Preferred Agents | Non-Preferred Agents" (Medicaid): name in black, then "Tier 2; PA; QL" in blue
Cell text keeps its line breaks as "\n"; clean.py joins them, because "cap-\nsule" and "50-\n30 mg" need different treatment.
"""
from __future__ import annotations
import re
from collections import Counter
from dataclasses import dataclass, field
import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)
# IGNORE_ACTUALTEXT: read what is printed (California hides "Generic Drug" behind the strengths). INHIBIT_SPACES: spaces only where the PDF has one
FLAGS = pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP | pymupdf.TEXT_IGNORE_ACTUALTEXT | pymupdf.TEXT_INHIBIT_SPACES


@dataclass
class Page:
    num: int
    kind: str = "other"                       # grid, lists, index, other
    rows: list = field(default_factory=list)  # dicts: type row/category, cells
    cols: tuple = ()
    roles: tuple = ()
    foot: str = ""
    problems: list = field(default_factory=list)


def lum(c):
    return .3 * c[0] + .59 * c[1] + .11 * c[2] if c and len(c) == 3 else (c[0] if c else 1)


def rgb(n):
    return ((n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255)


def chars(page):
    """x0, x1, baseline, middle, char, size, color number, italic, bold"""
    out = []
    for b in page.get_text("rawdict", flags=FLAGS)["blocks"]:
        for l in b.get("lines", []):
            if l["dir"][0] < .99:
                continue
            for s in l["spans"]:
                it = "Ital" in s["font"] or "Obli" in s["font"] or bool(s["flags"] & 2)
                bo = "Bold" in s["font"] or bool(s["flags"] & 16)
                for c in s["chars"]:
                    x0, y0, x1, y1 = c["bbox"]
                    out.append((x0, x1, c["origin"][1], (y0 + y1) / 2, c["c"], s["size"], s["color"], it, bo, len(out)))
    seen, one = set(), []                                  # some heads and rows are printed twice on the same spot
    for c in out:
        keys = [(c[4], round(c[0] + d), round(c[2] + e)) for d in (-.3, .3) for e in (-.3, .3)]
        if not c[4].isspace() and all(k in seen for k in keys): continue
        seen.update(keys); one.append(c)
    return one


def text_of(cs, keep_breaks=True) -> str:
    """Characters -> text. Lines by baseline; a gap wider than a fifth of the size is a space."""
    lines = []
    for c in sorted(cs, key=lambda c: (c[2], c[9])):
        if lines and abs(lines[-1][0][2] - c[2]) <= .35 * c[5]:
            lines[-1].append(c)
        else:
            lines.append([c])
    out = []
    for l in lines:
        # pieces as the PDF stores them, then the pieces from left to right: single glyphs may overlap ("0.5" with a dot of no width)
        l.sort(key=lambda c: c[9]); runs = []
        for c in l:
            if runs and -1.5 <= c[0] - runs[-1][-1][0] and c[0] - runs[-1][-1][1] < .3 * c[5]: runs[-1].append(c)
            else: runs.append([c])
        runs.sort(key=len, reverse=True); hosts = []
        for q in runs:                                            # a letter stored later than its neighbours goes into the gap printed for it
            for h in hosts:
                i = next((i for i in range(len(h) - 1) if h[i][1] <= q[0][0] + .06 * q[0][5] and h[i + 1][0] >= q[-1][1] - .06 * q[0][5]), None)
                if i is not None: h[i + 1:i + 1] = q; break
            else: hosts.append(q)
        l = [c for q in sorted(hosts, key=lambda q: q[0][0]) for c in q]
        t, end = "", None
        # a stored space that lies on top of the next letter, with no gap printed there, is no space ("Tie" + space + "r 3")
        keep, vis = [], [c for c in l if not c[4].isspace()]; k = 0
        for c in l:
            if not c[4].isspace(): k += 1
            elif 0 < k < len(vis) and vis[k][0] - vis[k - 1][1] < .08 * c[5] and vis[k][0] < c[0] + .5 * (c[1] - c[0]): continue
            keep.append(c)
        l = keep
        for c in l:
            if c[4].isspace() or c[4] == "\xa0":
                t += " "; end = max(end or c[1], c[0]); continue
            if c[4] == "." and c[1] - c[0] < .02 * c[5]: t = t.rstrip()                # the marketplace lists store "0.5" as 0, space, dot of no width, 5
            elif end is not None and c[0] - end > .22 * c[5]:
                t += " "
            t += c[4]; end = c[1]
        t = re.sub(r"\s+", " ", t).strip()
        if t:
            out.append(t)
    return ("\n" if keep_breaks else " ").join(out)


def geometry(page):
    """Horizontal and vertical lines, and filled boxes, whatever way they are drawn."""
    H, V, F = [], [], []
    for d in page.get_cdrawings():
        fill, stroke = d.get("fill"), d.get("color")
        for it in d["items"]:
            if it[0] == "l":
                (x0, y0), (x1, y1) = it[1], it[2]
                if d["type"] == "f":
                    continue
                if abs(y1 - y0) < .7 and abs(x1 - x0) > 4: H.append((min(x0, x1), max(x0, x1), y0, stroke))
                elif abs(x1 - x0) < .7 and abs(y1 - y0) > 4: V.append((x0, min(y0, y1), max(y0, y1), stroke))
            elif it[0] == "re":
                r = it[1]
                box(H, V, F, r, fill, stroke, d["type"])
        if d["type"] == "f" and d["items"][0][0] == "l" and len(d["items"]) <= 5:
            box(H, V, F, d["rect"], fill, stroke, "f")
    return H, V, F


def box(H, V, F, r, fill, stroke, kind):
    x0, y0, x1, y1 = r
    w, h = x1 - x0, y1 - y0
    if "f" in kind and fill:
        if h < 2 and w > 4: H.append((x0, x1, (y0 + y1) / 2, fill)); return
        if w < 2 and h > 4: V.append(((x0 + x1) / 2, y0, y1, fill)); return
        if w > 4 and h > 4: F.append((x0, y0, x1, y1, fill))
    if "s" in kind and w > 4 and h > 4:
        H += [(x0, x1, y0, stroke), (x0, x1, y1, stroke)]
        V += [(x0, y0, y1, stroke), (x1, y0, y1, stroke)]


# matched on the head's words without spaces and doubled letters: one New Mexico list prints its head twice, slightly moved ("PPrriioorr")
ROLES = [("category", r"therapeutic|^drugclas|^clas"), ("kind", r"brand.generic"), ("reference", r"^reference"), ("name", r"^brandname"), ("generic", r"generic"),
         ("tier", r"tier"), ("PA", r"^pa\W*$|prior"), ("QL", r"^ql\W*$|quantity|suply"), ("ST", r"step"), ("SP", r"special"),
         ("notes", r"requirement|limit|notes|coverage|coment"), ("name", r"medication|labelname|drugname|drug$|^name")]


def squeeze(t: str) -> str:
    return re.sub(r"(.)\1+", r"\1", re.sub(r"\s+", "", t.lower()))


def role_of(t: str) -> str:
    t = squeeze(t)
    return next((r for r, p in ROLES if re.search(p, t)), "") if t else ""


def cluster(vals, tol):
    out = []
    for v in sorted(vals):
        if out and v - out[-1][-1] <= tol: out[-1].append(v)
        else: out.append([v])
    return out


def header_boxes(F, cs):
    """Dark boxes with white bold words such as 'Drug name' or 'Tier': the table heads, one per table on the page."""
    dark = [f for f in F if lum(f[4]) < .68 and f[3] - f[1] < 70]
    bands = []
    for f in sorted(dark, key=lambda f: (f[1], f[0])):
        for b in bands:
            if abs(b[1] - f[1]) < 3 and abs(b[3] - f[3]) < 3 and f[0] - b[2] < 6 and b[0] - f[2] < 6:
                b[0], b[2] = min(b[0], f[0]), max(b[2], f[2]); break
        else:
            bands.append([f[0], f[1], f[2], f[3]])
    return [b for b in bands if b[2] - b[0] > 100]


def read_grid(page, num, cs, geo, template=None) -> Page:
    """template: [(x-boundaries of a table, roles)] learned from the other pages of the document."""
    out = Page(num)
    H, V, F = geo
    if not template:
        return out
    height = page.rect.height
    heads = header_boxes(F, cs)
    dark = [b for b in heads if not re.search(r"name|tier", text_of([c for c in cs if b[0] - 2 <= c[0] <= b[2] and b[1] <= c[3] <= b[3]], False), re.I)]
    heads = [b for b in heads if b not in dark]
    white = [c for c in cs if lum(rgb(c[6])) > .93 and not c[4].isspace()]
    ink = [c for c in cs if lum(rgb(c[6])) <= .93 or c[4].isspace()]
    used = 0
    for bounds, roles in template:
        L, R = bounds[0], bounds[-1]
        k = roles.index("name")
        nx0, nx1 = bounds[k], bounds[k + 1]
        top = max((b[3] for b in heads if b[0] < R - 20 and b[2] > L + 20 and b[1] < height * .5), default=None)
        # the rows end where lines cross the name column
        ys = [h[2] for h in H if h[0] < nx0 + 6 and h[1] > nx1 - 6 and h[1] <= R + 8 and h[0] >= L - 8]
        bands = [f for f in F if f[0] <= L + 6 and f[2] >= (R - 6 if "tier" not in roles and "kind" not in roles else min(R - 6, nx1 - 6)) and f[2] <= R + 8 and .68 <= lum(f[4]) < .985 and f[3] - f[1] < 75]
        bands += [(b[0], b[1], b[2], b[3], (.6, .6, .6)) for b in dark if b[0] <= L + 6 and b[2] >= R - 6]
        # one list colors each line of a heading again inside the box of the whole heading: only the outer box ends a row
        for b in bands: ys += [y for y in (b[1], b[3]) if not any(o[1] + 3 < y < o[3] - 3 for o in bands)]
        ys = [sum(c) / len(c) for c in cluster(ys, 1.6)]
        if top is not None: ys = [top] + [y for y in ys if y > top + 3]
        foot_rule = [h[2] for h in H if h[0] < L + 6 and h[1] > R - 6 and h[2] > height * .8]
        inside = [c for c in (ink + [c for c in white if any(b[1] <= c[3] <= b[3] for b in dark)] if dark else ink) if L - 2 <= (c[0] + c[1]) / 2 <= R + 2]
        if len(ys) < 2:
            continue
        sizes = sorted(c[5] for c in inside if c[4].isalpha())       # headings set larger than the rows, printed between the lines of a table
        big = [c for c in inside if sizes and c[5] > 1.25 * sizes[len(sizes) // 2] and c[3] > ys[0]]
        if len(big) > 3 and "kind" in roles:
            inside = [c for c in inside if c not in set(big)]
            for l in cluster([c[2] for c in big], 1.4 * max(c[5] for c in big)):      # a heading may take two lines
                t = [c for c in ink if min(l) - .1 <= c[2] <= max(l) + .1 and c[5] > 1.25 * sizes[len(sizes) // 2]]
                if any(c[4].isalpha() for c in t): out.rows.append({"type": "category", "text": text_of(t, False), "shade": .5, "y": round(min(c[3] for c in t), 1), "bold": True, "table": used, "heading": True})
        cells = [[] for _ in range(len(ys) - 1)]
        first_open = top is None
        for c in inside:
            y = c[3]
            for i in range(len(ys) - 1):
                if ys[i] <= y < ys[i + 1]:
                    cells[i].append(c); break
        above = [c for c in inside if first_open and c[3] < ys[0] and not c[4].isspace()]
        got = []
        if above:                                          # no head on this page: the first row has no line above it
            lo = min(c[3] for c in above)
            above = [c for c in inside if c[3] < ys[0] and c[3] >= lo - 3]
            cells.insert(0, above); ys.insert(0, lo - 8)
        parts = []
        for i, cc in enumerate(cells): parts += split_class(cc, ys[i], ys[i + 1], bounds, roles)
        for y0, y1, cc, bare in parts:
            if not any(not c[4].isspace() for c in cc): continue
            if bare: got.append({"type": "category", "text": text_of(cc, False), "shade": .8, "y": round(y0, 1), "bold": False}); continue
            mid = (y0 + y1) / 2
            shade = next((b for b in bands if b[1] - 1 <= mid <= b[3] + 1), None)
            by = [[] for _ in roles]
            for c in cc:
                x = (c[0] + c[1]) / 2
                j = max((j for j in range(len(roles)) if x >= bounds[j]), default=0)
                by[j].append(c)
            if shade:
                got.append({"type": "category", "text": text_of(cc, False), "shade": round(lum(shade[4]), 2), "y": round(y0, 1), "y1": round(y1, 1), "bold": sum(c[8] for c in cc) > len(cc) / 2})
                continue
            row = {"type": "row", "y": round(y0, 1), "y1": round(y1, 1), "x": [nx0, nx1]}
            for r, x in zip(roles, by):
                if r: row[r] = (row.get(r, "") + "\n" + text_of(x)).strip()
                elif any(not c[4].isspace() for c in x): out.problems.append(f"text in unnamed column: {text_of(x, False)[:40]}")
            nm = [c for c in by[k] if c[4].isalpha()]
            row["italic"] = sum(c[7] for c in nm) > len(nm) / 2 if nm else False
            if "generic" in roles and nm and not any(row.get(q) for q in roles if q and q not in ("name", "category")) and "category" not in roles and any(c[4].islower() for c in nm):
                got.append({"type": "category", "text": text_of(by[k], False), "shade": .8, "y": round(y0, 1), "bold": False}); continue        # a class printed like a drug, without its colored band
            mark = [c[4] for c in white if y0 <= c[3] < y1 and L - 16 <= c[0] <= L + 4 and c[4] in "gB" and c[5] < 8.5]
            if mark: row["mark"] = "".join(mark)
            got.append(row)
        for g in got: g["table"] = used
        out.rows += got
        used += 1
        if "tier" in roles and any(g["type"] == "row" for g in got): out.cols += ((bounds[roles.index("tier")], bounds[roles.index("tier") + 1]),)
        # words below the last line and above the foot: a row that lost its line
        last, end = ys[-1], min(foot_rule, default=height * .9)
        rest = [c for c in inside if last + 1 < c[3] < end - 1]
        key = min((y for _, _, y, t in line_starts(rest) if re.match(r"KEY ?:", t)), default=None)      # the page's key is no part of the last row
        if key: rest = [c for c in rest if c[2] < key - 2]
        if not any(not c[4].isspace() for c in rest): rest = []
        words = text_of(rest, False)
        t_at = roles.index("tier") if "tier" in roles else None
        marks = text_of([c for c in rest if bounds[t_at] <= (c[0] + c[1]) / 2 < bounds[t_at + 1]]).split("\n") if t_at is not None and rest else [""]
        if len(marks) == 1 and re.fullmatch(r"(Tier ?)?\d(/\d)?|\$0|HCR|E|NF", marks[0]):      # the last row of some marketplace pages has no line below it
            row = {"type": "row", "y": round(last, 1), "y1": round(max(c[3] for c in rest) + 5, 1), "x": [nx0, nx1], "italic": False, "table": used - 1}
            for j, q in enumerate(roles):
                if q: row[q] = (row.get(q, "") + "\n" + text_of([c for c in rest if bounds[j] <= (c[0] + c[1]) / 2 < bounds[j + 1]])).strip()
            out.rows.append(row); rest = []
        elif re.match(r"(Drug )?Tier \d ?:|KEY|AL:|PA:|Effective", words): out.foot = words
        elif rest: out.problems.append("text below the last row: " + text_of(rest, False)[:80])
        lost = [c for c in inside if top is not None and top < c[3] < ys[0] and not c[4].isspace()]
        if lost: out.problems.append("text above the first row: " + text_of(lost, False)[:80])
    if any(r.get("heading") for r in out.rows): out.rows.sort(key=lambda r: (r["table"], r["y"]))
    out.kind = "grid" if any(r["type"] == "row" for r in out.rows) else "other"
    return out


def split_class(cc, y0, y1, bounds, roles):
    """A class line without its band and rules sits between two drugs: three printed rows in one box. It runs on over the border of the name column."""
    whole = [(y0, y1, cc, False)]
    if "tier" not in roles: return whole
    a, b, edge = bounds[roles.index("tier")], bounds[roles.index("tier") + 1], bounds[roles.index("name") + 1]
    tiers = [y for _, _, y, t in line_starts([c for c in cc if a <= (c[0] + c[1]) / 2 < b]) if re.match(r"Tier ?\d", t)]
    if len(tiers) != 2: return whole
    for y in sorted({round(c[2], 1) for c in cc if tiers[0] + 3 < c[2] < tiers[1] - 3}):
        l = sorted((c for c in cc if abs(c[2] - y) < 1 and not c[4].isspace()), key=lambda c: c[0])
        if any(p[1] <= edge + 6 and q[1] >= edge - 1 and q[0] - p[1] < 4 and p[0] < edge < q[1] + 6 for p, q in zip(l, l[1:])) and l[0][0] < edge - 40 and text_of(l, False)[:1].isupper() and any(c[4].islower() for c in l[:6]):
            m = l[0][3]
            return [(y0, m - 6, [c for c in cc if c[2] < y - 1], False), (m - 6, m + 6, [c for c in cc if abs(c[2] - y) < 1], True), (m + 6, y1, [c for c in cc if c[2] > y + 1], False)]
    return whole


def learn(page, cs, geo):
    """Tables with a printed head on this page -> [(boundaries, roles, head text)]"""
    H, V, F = geo
    found = []
    for hx0, hy0, hx1, hy1 in header_boxes(F, cs):
        head = [c for c in cs if hx0 - 2 <= c[0] and c[1] <= hx1 + 4 and hy0 - 1 <= c[3] <= hy1 + 1]
        words = squeeze(text_of(head, False))
        if not re.search(r"tier|brand-generic|^drugnamegenericname(drugnamegenericname)?$", words) or not re.search(r"name|medication|drug", words): continue
        ends = Counter()
        for x0, x1, y, _ in H:
            if y > hy1 - 1 and x0 >= hx0 - 4 and x1 <= hx1 + 4 and y < hy1 + 700:
                ends[round(x0, 1)] += 1; ends[round(x1, 1)] += 1
        for x, y0, y1, _ in V:
            if hx0 - 3 <= x <= hx1 + 3: ends[round(x, 1)] += 1
        groups = cluster(ends, 3.2)
        b = [sum(x * ends[x] for x in g) / sum(ends[x] for x in g) for g in groups if sum(ends[x] for x in g) >= 2 or len(ends) < 12]
        if len(b) < 3: continue
        b[0], b[-1] = min(b[0], hx0), max(b[-1], hx1)
        roles = []
        for i in range(len(b) - 1):
            cell = [c for c in head if b[i] <= (c[0] + c[1]) / 2 < b[i + 1]]
            roles.append(role_of(text_of(cell, False)))
        # one head over two tables side by side
        cut = [i for i, r in enumerate(roles) if r == "name"]
        parts = [(a, z) for a, z in zip(cut, cut[1:] + [len(roles)])] if len(cut) > 1 else [(0, len(roles))]
        for a, z in parts:
            rb, rr = b[a:z + 1], roles[a:z]
            if len(rr) > 1 and not rr[-1] and rr[-2] == "notes": rr[-1] = "notes"          # New Mexico booklets: a second, unnamed notes column
            while rr and not rr[-1] and rb[-1] - rb[-2] < 20: rb, rr = rb[:-1], rr[:-1]
            if any(abs(rb[0] - f[0][0]) < 5 for f in found): continue                     # the same head drawn twice
            if "name" in rr and ("tier" in rr or "kind" in rr or rr == ["name", "generic"]):
                found.append((tuple(round(x, 1) for x in rb), tuple(rr), text_of(head, False)))
    return found


TIER = re.compile(r"\bTier\b", re.I)


def read_lists(page, num, cs, geo) -> Page:
    """Medicaid design: two lists, preferred and not preferred."""
    out = Page(num)
    H, V, F = geo
    heads = [b for b in F if lum(b[4]) < .55 and b[3] - b[1] < 40 and b[2] - b[0] > 150]
    titles = [(text_of([c for c in cs if b[0] <= c[0] <= b[2] and b[1] <= c[3] <= b[3]], False), b) for b in heads]
    titles = [(t, b) for t, b in titles if re.search(r"preferred", t, re.I)]
    if len(titles) != 2: return out
    titles.sort(key=lambda t: t[1][0])
    top, split, left, right = titles[0][1][3], titles[1][1][0], titles[0][1][0], titles[1][1][2]
    ink = [c for c in cs if c[3] > top]
    # the legend at the foot
    legend_y = min((c[2] for c in line_starts(ink) if re.match(r"(Tier 1:|AL:|PA:)", c[3])), default=page.rect.height * .97)
    out.foot = text_of([c for c in ink if c[2] > legend_y - 3], False)
    # a full page can print its last drugs on top of the legend: the legend is black, a drug's codes are blue
    over, foot = [], sorted((c for c in ink if c[2] >= legend_y - 3), key=lambda c: c[9])
    k = 0
    while k < len(foot):
        if blue(foot[k]) and not foot[k][4].isspace():
            i = j = k
            while i and abs(foot[i - 1][2] - foot[k][2]) < .5 and foot[i - 1][0] < foot[i][0] + 1: i -= 1
            while j + 1 < len(foot) and abs(foot[j + 1][2] - foot[k][2]) < .5 and foot[j + 1][0] > foot[j][0] - 1: j += 1
            over.append(foot[i:j + 1]); k = j
        k += 1
    ink = [c for c in ink if c[2] < legend_y - 3]
    grey = [f for f in F if .55 < lum(f[4]) < .97 and f[3] - f[1] < 60 and f[2] - f[0] > 100]
    wide = sorted(h[2] for h in H if h[0] <= left + 5 and h[1] >= right - 5)
    vert = [(v[1], v[2]) for v in V if abs(v[0] - split) < 4]
    body = Counter()
    for c in ink:
        if c[4].isalpha(): body[round(c[5], 1)] += 1
    seq = []
    for side, a, b in (("preferred", left - 3, split), ("not preferred", split, right + 5)):
        lines = []
        for c in sorted((c for c in ink if a <= c[0] < b), key=lambda c: (c[2], c[0])):
            if lines and abs(lines[-1][0][2] - c[2]) <= 3: lines[-1].append(c)
            else: lines.append([c])
        for l in lines:
            l = sorted((c for c in l), key=lambda c: c[0])
            if any(not c[4].isspace() for c in l): seq.append((l[0][2], side, l))
    cats, items = [], []
    for y, side, l in seq:
        m = l[0][3]
        in_grey = any(f[1] - 1 <= m <= f[3] + 1 for f in grey)
        beside = any(v0 - 1 <= m <= v1 + 1 for v0, v1 in vert)       # the line between the two lists is drawn only beside drugs
        if not beside and not in_grey and any(blue(c) and not c[4].isspace() for c in l):   # a last drug printed below the closed table
            beside = True
            while cats and cats[-1][1] == side and not cats[-1][3] and 0 < y - cats[-1][0] < 1.35 * l[0][5] and not any(cats[-1][0] < h < y for h in wide):
                items.append(cats.pop()[:3]); y = items[-1][0]       # its name's first line
            y = l[0][2]
        if in_grey or not beside: cats.append((y, side, l, in_grey))
        else: items.append((y, side, l))
    items.sort(key=lambda t: t[0])
    rows = []
    for g in cats_join(cats, split): rows.append(g)
    for side in ("preferred", "not preferred"):
        cur = None
        for y, s, l in items:
            if s != side: continue
            vis = [c for c in l if not c[4].isspace()]
            first_blue = blue(vis[0])
            brk = cur is not None and any(r["type"] == "category" and cur["y"] < r["y"] < y for r in rows)
            if cur is None or brk or (not first_blue and cur["tail"]):
                cur = {"type": "row", "y": round(y, 1), "side": side, "head": [], "tail": [], "italic": vis[0][7]}
                rows.append(cur)
            for c in l: (cur["tail"] if blue(c) and not c[4].isspace() or (c[4].isspace() and cur["tail"] and blue(c)) else cur["head"]).append(c)
    for r in rows:
        if r["type"] == "row":
            h, t = text_of(r.pop("head")), text_of(r.pop("tail"))
            r["name"], r["notes"] = re.sub(r"\s*[-–]\s*$", "", h), t
    for run in over:
        h, t = [c for c in run if not blue(c)], [c for c in run if blue(c)]
        rows.append({"type": "row", "y": round(run[0][2], 1), "side": "preferred" if run[0][0] < split else "not preferred", "italic": run[0][7],
                     "name": re.sub(r"\s*[-–]\s*$", "", text_of(h)), "notes": text_of(t), "over legend": True})
    rows.sort(key=lambda r: (r["y"], 0 if r["type"] == "category" else 1, r.get("side") != "preferred"))
    out.rows = rows
    out.kind = "lists" if any(r["type"] == "row" for r in rows) else "other"
    return out


def blue(c):
    r, g, b = rgb(c[6])
    return b - r > .2


def line_starts(cs):
    ls = []
    for c in sorted((c for c in cs if not c[4].isspace()), key=lambda c: (c[2], c[0])):
        if ls and abs(ls[-1][0][2] - c[2]) <= 2: ls[-1].append(c)
        else: ls.append([c])
    return [(0, 0, l[0][2], text_of(l, False)) for l in ls]


def cats_join(cats, split):
    """Words of a class line that runs over the middle are put back together; a class over two printed lines becomes one."""
    ys = []
    for y, side, l, g in sorted(cats, key=lambda c: c[0]):
        if ys and abs(ys[-1][0] - y) <= 3: ys[-1][1].extend(l)
        elif ys and ys[-1][2] == g and y - ys[-1][3] < 1.35 * l[0][5]: ys[-1][1].extend(l); ys[-1][3] = y
        else: ys.append([y, list(l), g, y])
    return [{"type": "category", "text": text_of(l, False), "shade": 0.87 if g else 1.0, "y": round(y, 1), "bold": False} for y, l, g, _ in ys]


def read_pairs(page, num, cs, geo) -> Page:
    """TennCare and Louisiana: tables with one column of preferred and one of not preferred drugs, each drug in its own box, no tiers."""
    out = Page(num)
    H, V, F = geo
    lines = [l for l in line_starts(cs)]
    heads = [(y, t) for _, _, y, t in lines if re.search(r"^Preferred Drugs\s+Non-Preferred Drugs|Drugs on PDL\s+Drugs on NPDL", t)]
    if not heads: return out
    if any(c[4] in "<>" for c in cs):                              # TennCare prints "at least" as an underlined ">": the line is a drawing, not a letter
        under = [d["rect"] for d in page.get_cdrawings() if d["rect"][3] - d["rect"][1] < 1.5 and d["rect"][2] - d["rect"][0] < 14]
        cs = [c[:4] + ({">": "≥", "<": "≤"}[c[4]],) + c[5:] if c[4] in "<>" and any(r[0] <= c[0] + 1 and r[2] >= c[1] - 1.2 and -1 < r[1] - c[2] < .3 * c[5] for r in under) else c for c in cs]
    vx = Counter(round(v[0]) for v in V)
    xs = [sum(g) / len(g) for g in cluster([v[0] for v in V if v[2] > heads[0][0]], 3)]
    louisiana = "NPDL" in heads[0][1]
    if len(xs) < (4 if louisiana else 3): return out
    xs = [xs[0], xs[1], xs[2], xs[-1]] if louisiana else [xs[0], xs[len(xs) // 2], xs[-1]]
    ends = [h[0] for h in heads[1:]] + [page.rect.height * .94]
    done = 0
    for (hy, _), end in zip(heads, ends):
        title, section, note = [], [], []                            # the bold lines above the table; "Please refer to the OTC Drug Formulary" is a note
        for y in sorted({round(c[2]) for c in cs if max(done, hy - 62) < c[2] < hy - 6 and c[8] and c[4].isalpha()}):
            l = [c for c in cs if abs(c[2] - y) < 1.2]
            t, size = text_of(l, False), max((c[5] for c in l if not c[4].isspace()), default=0)
            to = section if size > 13 else note if size < 9.5 else title       # "IX. IMMUNOLOGIC" is set larger; small raised words hold for the whole class
            if t and t not in to and not re.match(r"Please|For details|\*", t): to.append(t)
        if not louisiana:
            if section: out.rows.append({"type": "category", "text": " ".join(section), "shade": 1.0, "y": round(hy - 21, 1), "bold": True})
            if title: out.rows.append({"type": "category", "text": " ".join(title), "shade": 1.0, "y": round(hy - 20, 1), "bold": True, "part": True, "note": " ".join(note)})
        cols = [("category", xs[0], xs[1]), ("preferred", xs[1], xs[2]), ("not preferred", xs[2], xs[3])] if louisiana else [("preferred", xs[0], xs[1]), ("not preferred", xs[1], xs[2])]
        table_end = max((v[2] for v in V if v[1] < end and v[2] > hy), default=end)
        done = max((v[2] for v in V if hy - 20 < v[1] < end - 25 and v[2] > hy and v[2] < end), default=hy) + 1
        for side, a, b in cols:
            ys = [sum(g) / len(g) for g in cluster([h[2] for h in H if h[0] < a + 8 and h[1] > b - 8 and hy < h[2] < min(end + 14, table_end + 2)], 1.6)]
            for y0, y1 in zip(ys, ys[1:]):
                cell = [c for c in cs if a <= (c[0] + c[1]) / 2 < b and y0 <= c[3] < y1]
                t = text_of(cell)
                mid = (y0 + y1) / 2
                if not t or t == "N/A" or not any(abs(v[0] - a) < 4 and v[1] - 1 <= mid <= v[2] + 1 for v in V): continue        # between two tables there is no line at the side
                if side == "category":
                    if not t.startswith("*"): out.rows.append({"type": "category", "text": t.replace("\n", " "), "shade": .9, "y": round(y0 - 2, 1), "bold": True, "part": not t.isupper()})
                    continue
                big = max((c[5] for c in cell if c[4].isalpha()), default=1)        # not the sign ®, sometimes set larger than the name
                small = lambda c: not louisiana and c[5] < .8 * big and c[4] not in "®™"          # TennCare prints the codes small and raised: "morphine soln PA, QL"
                codes, name = text_of([c for c in cell if small(c)], False), text_of([c for c in cell if not small(c)])
                if re.fullmatch(r"(Non-)?Preferred Drugs|NONE|Drugs on N?PDL.*", name.strip()): continue
                if louisiana and name.isupper() and any(.8 < lum(f[4]) < .96 and f[0] < a + 6 and f[2] > b - 8 and f[1] <= mid <= f[3] for f in F): continue      # "INHALATION" on a blue band is a heading
                out.rows.append({"type": "row", "y": round(y0, 1), "side": side, "name": name, "notes": codes, "italic": False})
    out.rows.sort(key=lambda r: (r["y"], r["type"] != "category", r.get("side") != "preferred"))
    out.kind = "pairs" if any(r["type"] == "row" for r in out.rows) else "other"
    return out


def read_medical(page, num, cs, geo) -> Page:
    """Medical Product Drug List: procedure code, product, price band, five columns of marks; every cell has drawn lines."""
    out = Page(num)
    H, V, F = geo
    at = [y for _, _, y, t in line_starts(cs) if "PRODUCT NAME" in t and "COINS BAND" in t]
    if not at: return out
    rules = [h for h in H if h[2] > at[0] - 2 and h[1] - h[0] < 700]                 # cell borders; a frame runs around the whole page
    ys = [sum(g) / len(g) for g in cluster([h[2] for h in rules], 1.6)]
    x0, x1 = min((h[0] for h in rules), default=0), max((h[1] for h in rules), default=0)
    xs = [sum(g) / len(g) for g in cluster([v[0] for v in V if v[2] > at[0] and x0 - 2 < v[0] < x1 + 2], 3)]
    if len(xs) != 9 or len(ys) < 2:
        out.problems.append(f"medical list with {len(xs)} column lines"); return out
    top = max((h[2] for h in H if h[2] < at[0] - 4), default=0)
    cell = lambda a, b, y0, y1: text_of([c for c in cs if a <= (c[0] + c[1]) / 2 < b and y0 <= c[3] < y1])
    heads = [re.sub(r"\s+", " ", cell(a, b, top, ys[0])) for a, b in zip(xs, xs[1:])]
    for y0, y1 in zip(ys, ys[1:]):
        t = [cell(a, b, y0, y1) for a, b in zip(xs, xs[1:])]
        if not any(t): continue
        out.rows.append({"type": "row", "y": round(y0, 1), "y1": round(y1, 1), "code": t[0], "name": t[1], "band": t[2], "marks": {h: x for h, x in zip(heads[3:], t[3:]) if x}, "italic": False})
    left = [c for c in cs if c[3] > ys[-1] and not c[4].isspace()]
    out.foot = text_of(left, False)
    if out.rows: out.kind = "medical"
    return out
