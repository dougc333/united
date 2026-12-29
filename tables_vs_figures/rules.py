"""Tell tables from figures on one PDF page, with code only.

A TABLE carries its meaning in rows and columns of words: every value is printed, and its place under a heading says what it is.
A FIGURE carries its meaning in marks: length, position, angle, colour, arrows or a picture. Take the marks away and something is lost.

    look(page) -> {"label": table|figure|both|text|picture, "doubt": 0..1, "regions": [{kind, why, box}], ...}

"picture" is a page with a large photo or drawing but no table and no figure that the code can see.
"""
import contextlib, io, re, statistics as st
from collections import defaultdict
import pymupdf

R = pymupdf.Rect
NUM = re.compile(r"^[(\-–+]?\$?[\d,]*\.?\d+[%KMB)]?\*?$")
BIG = re.compile(r"^[<>~+\-–]?\d[\d,.]*\s?(%|[KMBx]|million|billion|out of|in \d+)$|^[<>~+\-–]?\$\d[\d,.]*\s?([KMB]|million|billion)?$|^\d+ (in|of|out of) \d+$", re.I)
CAP_T = re.compile(r"^\s*(table|tabla|exhibit)\s?[A-Z]?\d*[\d.]*\s?[:.\-–|]", re.I)
CAP_F = re.compile(r"^\s*(figures?|figura|chart|gr[aá]fic[oa])\s?[A-Z]?\d[\d.]*\s?([:.\-–|]|and|&|$)", re.I)


def coloured(c):
    """A real colour, not white, grey or black."""
    return bool(c) and len(c) >= 3 and max(c[:3]) - min(c[:3]) > .12


def visible(c):
    return bool(c) and min(c[:3]) < .97


def lines_of(page):
    out = []
    for b in page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
        for l in b.get("lines", []):
            sp = [s for s in l["spans"] if s["text"].strip()]
            if sp:
                out.append(dict(text="".join(s["text"] for s in l["spans"]).strip(), box=R(l["bbox"]), size=max(s["size"] for s in sp), flat=abs(l["dir"][1]) < .1))
    return out


def drawn_tables(page, n):
    """Tables with drawn cells. Each needs 2 rows, 2 columns and at least 4 in 10 cells filled."""
    if not 2 <= n <= 4000:
        return []
    found = []
    with contextlib.redirect_stdout(io.StringIO()):
        try: tabs = page.find_tables(strategy="lines_strict").tables
        except Exception: tabs = []
    for t in tabs:
        rows = t.extract(); cells = [c for r in rows for c in r]
        full = [c for c in cells if c and c.strip()]
        two = sum(sum(bool(c and c.strip()) for c in r) >= 2 for r in rows)
        if t.row_count >= 2 and t.col_count >= 2 and len(full) >= 4 and len(full) >= .4 * len([c for c in cells if c is not None]) and two >= 2:
            found.append(dict(kind="table", why=f"drawn grid, {t.row_count} rows by {t.col_count} columns", box=R(t.bbox), rows=t.row_count, cols=t.col_count))
    return found


def aligned_tables(words, W):
    """Tables without cells: at least 4 rows running where short pieces of text start (or end) at the same places."""
    rows = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        y = (w[1] + w[3]) / 2
        if rows and abs(y - rows[-1]["y"]) < .45 * (w[3] - w[1]): rows[-1]["w"].append(w)
        else: rows.append(dict(y=y, w=[w]))
    for r in rows:
        ws = sorted(r["w"]); h = max(3, st.median(w[3] - w[1] for w in ws)); segs = [[ws[0]]]
        for a, b in zip(ws, ws[1:]):
            if b[0] - a[2] > 1.1 * h: segs.append([b])
            else: segs[-1].append(b)
        r["s"] = [(s[0][0], s[-1][2], len(s), " ".join(w[4] for w in s)) for s in segs]; r["h"] = h
    out, run = [], []

    def close():
        multi = [r for r in run if len(r["s"]) >= 2]
        if len(multi) >= 4:
            segs = [s for r in multi for s in r["s"]]
            nums = sum(bool(NUM.match(s[3])) for s in segs) / len(segs)
            cols = st.median(len(r["s"]) for r in multi); words_in = st.median(s[2] for s in segs)
            dots = sum("....." in s[3] or "_____" in s[3] or ". . ." in s[3] for s in segs)
            full = [(p[1] - p[0]) / max(1, q[0] - p[0]) for r in multi for p, q in zip(r["s"], r["s"][1:])]
            running = nums < .1 and words_in >= 2.5 and st.median(full) > .72  # lines that fill their column are running text
            boxes = sum(s[3][:1] in "☐□£¨❑❏" for s in segs) >= 3 or sum("signature" in s[3].lower() or "firma" in s[3].lower() for s in segs) >= 1  # a form
            bullets = sum(s[3].strip() in "•·-–▪■oO✓□☐*" for s in segs) / len(segs)
            last = [r["s"][-1][3] for r in multi]; toc = all(x.isdigit() for x in last) and [int(x) for x in last] == sorted(int(x) for x in last) and cols == 2
            if not dots and not toc and not running and not boxes and bullets < .2 and (cols >= 3 and words_in <= 4 or cols >= 2 and nums >= .3 and words_in <= 5):
                b = R(min(s[0] for s in segs), run[0]["y"] - 6, max(s[1] for s in segs), run[-1]["y"] + 6)
                out.append(dict(kind="table", why=f"{len(multi)} rows in {cols:.0f} aligned columns, no cells drawn", box=b, rows=len(multi), cols=int(cols), nums=nums))
        run.clear()

    for r in rows:
        if run:
            last = next((x for x in reversed(run) if len(x["s"]) >= 2), None)
            near = r["y"] - run[-1]["y"] < 3.2 * r["h"]
            if near and len(r["s"]) >= 2 and last:
                edges = [e for s in last["s"][1:] for e in (s[0], s[1], (s[0] + s[1]) / 2)]
                hit = sum(any(abs(e - f) < 5 for e in edges for f in (s[0], s[1], (s[0] + s[1]) / 2)) for s in r["s"][1:])
                if hit < .5 * (len(r["s"]) - 1): close()
            elif not near or sum(len(x["s"]) < 2 for x in run[-2:]) == 2: close()
        if run or len(r["s"]) >= 2: run.append(r)
    if run: close()
    return out


def ruled_tables(draws, words, W, H):
    """Tables with only lines or shading between rows: 3 or more rules of one width, and an empty gutter running down between them."""
    seg = defaultdict(list)
    for d in draws:
        for i in d["items"]:
            if i[0] == "l" and abs(i[1].y - i[2].y) < 1: seg[round(i[1].y / 2)].append((min(i[1].x, i[2].x), max(i[1].x, i[2].x)))
            elif i[0] == "re" and i[1].width > 8:
                r = i[1]
                for y in ({r.y0} if r.height < 3 else {r.y0, r.y1}): seg[round(y / 2)].append((r.x0, r.x1))
    rules = []
    for y, ss in seg.items():
        ss.sort(); a, b = ss[0]
        for c, d in ss[1:]:
            if c - b < 4: b = max(b, d)
            else:
                if b - a > .3 * W: rules.append((y * 2, a, b))
                a, b = c, d
        if b - a > .3 * W: rules.append((y * 2, a, b))
    out, used = [], set()
    for y, a, b in sorted(rules):
        if (y, a) in used: continue
        same = sorted(r for r in rules if abs(r[1] - a) < 8 and abs(r[2] - b) < 8)
        used |= {(r[0], r[1]) for r in same}; ys = [same[0][0]]
        for r in same[1:]:
            if r[0] - ys[-1] > 6: ys.append(r[0])
        if len(ys) < 3: continue
        ws = [w for w in words if a - 3 < w[0] and w[2] < b + 3 and ys[0] - 2 < (w[1] + w[3]) / 2 < ys[-1] + 2]
        bands = [[w for w in ws if p - 1 < (w[1] + w[3]) / 2 < q + 1] for p, q in zip(ys, ys[1:])]
        if len(ws) < 8: continue
        gut = []  # x places no word crosses, with words both sides
        for x in range(int(a + .08 * (b - a)), int(b - .05 * (b - a)), 3):
            if sum(w[0] - 2 < x < w[2] + 2 for w in ws) <= .01 * len(ws):
                both = sum(any(w[2] <= x for w in g) and any(w[0] >= x for w in g) for g in bands if g)
                if both >= 2 and both >= .5 * sum(bool(g) for g in bands): gut.append(x)
        cols = 1 + sum(1 for i, x in enumerate(gut) if not i or x - gut[i - 1] > 3)
        ends = [g[-1][4] for g in ([sorted(g) for g in bands if g])]
        if cols == 2 and all(e.isdigit() for e in ends) and [int(e) for e in ends] == sorted(int(e) for e in ends): continue  # contents page
        if cols >= 2:
            full = sum(bool(g) for g in bands)
            out.append(dict(kind="table", why=f"{full} rows between {len(ys)} rules, {cols} columns", box=R(a, ys[0], b, ys[-1]), rows=full, cols=cols))
    return out


def tiled_tables(draws, words, W, H):
    """Tables built from filled boxes laid edge to edge: 2 or more rows split at the same place, with words on both sides."""
    boxes = [R(i[1]) for d in draws if d.get("fill") for i in d["items"] if i[0] == "re" and i[1].width > .08 * W and i[1].height > 9 and i[1].width < .9 * W]
    if not 4 <= len(boxes) <= 1500: return []
    said = lambda r: sum(r.contains(pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)) and not NUM.match(w[4]) for w in words)
    left = defaultdict(list); split = defaultdict(dict)
    for r in boxes: left[round(r.x0 / 3)].append(r)
    for a in boxes:
        for k in (-1, 0, 1):
            for b in left.get(round(a.x1 / 3) + k, []):
                if abs(a.y0 - b.y0) < 2 and abs(a.y1 - b.y1) < 2 and abs(a.x1 - b.x0) < 3: split[round(a.x1 / 6)][round(a.y0 / 3)] = (a, b)
    out = []
    for rows in split.values():
        good = [(a, b) for a, b in rows.values() if said(a) and words and any(b.contains(pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)) for w in words)]
        if len(good) >= 2 and sum(said(a) + said(b) for a, b in good) >= 6:
            box = R(good[0][0])
            for a, b in good: box |= a; box |= b
            out.append(dict(kind="table", why=f"{len(good)} rows of filled cells split at one place", box=box, rows=len(good), cols=2))
    return sorted(out, key=lambda t: -abs(t["box"]))[:1]


def axes(words, W, H):
    """Axis scales: 4 or more numbers in a line, evenly spaced on the page and rising by the same step."""
    vals = []
    for w in words:
        t = w[4].replace("$", "").replace(",", "").replace("%", "").replace("(", "-").replace(")", "").replace("–", "-").rstrip("KMBkmb")
        try: v = float(t)
        except ValueError: continue
        vals.append((v, w, "%" in w[4] or "$" in w[4]))
    found = []
    for across in (0, 1):  # 0: scale runs down the page, 1: along it
        groups = defaultdict(list)
        for v, w, u in vals:
            keys = {("e", round((w[2] if not across else w[3]) / 3)), ("c", round((w[0] + w[2] if not across else w[1] + w[3]) / 6))}
            for k in keys: groups[k].append((((w[1] + w[3]) / 2 if not across else (w[0] + w[2]) / 2), v, w, u))
        for g in groups.values():
            g.sort(key=lambda x: x[0]); i = 0
            while i < len(g) - 3:
                j = i + 1; dp, dv = g[j][0] - g[i][0], g[j][1] - g[i][1]
                while j + 1 < len(g) and dp > 6 and dv and abs(g[j + 1][0] - g[j][0] - dp) < .12 * dp + 1 and abs(g[j + 1][1] - g[j][1] - dv) < 1e-6 + abs(dv) * .01: j += 1
                n = j - i + 1; plain = abs(dv) in (1, -1) and not g[i][3]  # 1,2,3 is a numbered list; years are column heads
                span = g[j][0] - g[i][0]
                run = [x[2] for x in g[i:j + 1]]; beside = 0
                for w in run:  # an axis number stands alone; in a table or a list it has neighbours
                    h = w[3] - w[1]
                    for v in words:
                        if v is w: continue
                        if not across and abs(v[1] - w[1]) < .4 * h and (0 < v[0] - w[2] < 3 * h and not NUM.match(v[4]) or NUM.match(v[4]) and abs(v[1] - w[1]) < .12 * h and abs(v[0] - w[0]) > 2): beside += 1; break
                        if across and NUM.match(v[4]) and abs(v[0] + v[2] - w[0] - w[2]) < h and .5 * h < abs(v[1] - w[1]) < 3 * h: beside += 1; break
                if n >= 4 and beside < .5 * n and not plain and span > .06 * (W if across else H):
                    b = R(g[i][2][:4])
                    for x in g[i:j + 1]: b |= R(x[2][:4])
                    found.append(dict(kind="axis", why=f"scale with {n} even steps ({g[i][2][4]} to {g[j][2][4]})", box=b))
                i = j if j > i + 1 else i + 1
    one = {tuple(round(v / 4) for v in f["box"]): f for f in found}.values()
    again = defaultdict(int)
    for f in one: again[f["why"]] += 1
    return [f for f in one if again[f["why"]] < 3]  # the same scale three times over is a table heading


def marks(draws, W, H, words):
    """Bars, wedges, plotted lines and dots: filled shapes whose size differs while one edge is shared."""
    bars, curvy, lines, area = [], [], [], W * H
    for d in draws:
        b = R(d["rect"]); its = d["items"]; fill = d.get("fill")
        kinds = [i[0] for i in its]
        if "c" in kinds and fill and min(fill[:3]) < .92 and max(fill[:3]) > .15 and .0004 * area < abs(b) < .2 * area: curvy.append((b, fill, kinds, [p for i in its if i[0] in "lc" for p in (i[1], i[-1])]))
        if "c" not in kinds and visible(fill):
            for i in its:
                if i[0] == "re":
                    r = R(i[1])
                    if r.width > 2 and r.height > 2 and abs(r) < .12 * area: bars.append((r, tuple(round(x, 2) for x in fill)))
        if d["type"] == "s" and len(its) >= 3 and set(kinds) == {"l"}:
            slant = sum(abs(i[1].x - i[2].x) > 2 and abs(i[1].y - i[2].y) > 1 for i in its)  # each drawn piece, not the jumps between pieces
            joined = sum(abs(i[2] - k[1]) < 1 for i, k in zip(its, its[1:]))
            if slant >= 2 and joined >= 2 and b.width > .08 * W: lines.append(b)
    out = []
    for side in ("left", "bottom"):  # bars lying down share a left edge, standing bars share a bottom edge
        g = defaultdict(list)
        for r, f in bars:
            if side == "left" and r.height < .06 * H: g[round(r.x0 / 2), round(r.height / 2)].append((r, f))
            if side == "bottom" and r.width < .15 * W: g[round(r.y1 / 2), round(r.width / 2)].append((r, f))
        for v in g.values():
            size = [r.width if side == "left" else r.height for r, _ in v]
            if len(v) >= 3 and len({round(s) for s in size}) >= 3 and max(size) > 1.15 * min(size) and max(size) > 25 and any(coloured(f) or max(f) < .8 for _, f in v):
                b = R(v[0][0])
                for r, _ in v: b |= r
                printed = sum("%" in w[4] and bool(NUM.match(w[4])) and b.contains(R(w[:4])) for w in words)
                if not (len({round(s) for s in size}) >= 4 and printed >= .8 * len(v)) and st.median(sum(r.contains(pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)) for w in words if not NUM.match(w[4])) for r, _ in v) > 2: continue  # shaded rows or headings
                if len({round(s) for s in size}) < 4 and sum(bool(NUM.match(w[4])) and (b + (-30, -30, 60, 30)).contains(R(w[:4])) for w in words) < 3: continue
                out.append(dict(kind="bars", why=f"{len(v)} bars of different lengths from one edge", box=b, lying=side == "left", n=len({round(s) for s in size})))
    lines = [b for b in lines if sum(bool(NUM.match(w[4])) and (b + (-50, -50, 50, 50)).contains(R(w[:4])) for w in words) >= 3]
    if len(lines) >= 1:
        b = R(lines[0]); [b := b | x for x in lines]
        out.append(dict(kind="line", why=f"{len(lines)} plotted lines", box=b))
    return out, curvy


def wedges(curvy, W, H, words):
    """Pie: 2 or more filled slices in different colours whose points meet at the middle of a round shape."""
    g = [c for c in curvy if min(c[0].width, c[0].height) > .02 * W and "l" in c[2]]
    for a in g:
        near = [c for c in g if not (R(a[0]) + (-3, -3, 3, 3)).intersect(c[0]).is_empty]
        b = R(a[0])
        for c in near: b |= c[0]
        if not (.85 < b.width / max(1, b.height) < 1.18 and b.width > .08 * W): continue
        mid = (b.tl + b.br) / 2; rad = (b.width + b.height) / 4
        def ring(c):  # every corner on the outer edge or on one inner edge
            ds = [abs(p - mid) / rad for p in c[3]]; inner = [d for d in ds if d < .9]
            return all(d < 1.12 for d in ds) and len(ds) > len(inner) >= 2 and .3 < min(inner) and max(inner) - min(inner) < .1
        rings = [c for c in near if ring(c)]
        if len({tuple(round(x, 1) for x in c[1]) for c in rings}) >= 2 and sum('%' in w[4] and (b + (-.3 * b.width, -.3 * b.width, .3 * b.width, .3 * b.width)).contains(R(w[:4])) for w in words) >= 2: return [dict(kind="pie", why=f"ring of {len(rings)} slices", box=b)]
        near = [c for c in near if any(abs(p - mid) < .16 * rad for p in c[3]) and all(abs(p - mid) < .16 * rad or abs(abs(p - mid) - rad) < .12 * rad for p in c[3])]
        if len({tuple(round(x, 1) for x in c[1]) for c in near}) >= 2: return [dict(kind="pie", why=f"{len(near)} slices meeting at the middle", box=b)]
    return []


def flatness(page, box):
    """Share of an image held by its 6 commonest colours: high for charts and drawings, low for photos."""
    z = min(1, 120 / max(1, box.width))
    p = page.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=box, alpha=False); s = p.samples; c = defaultdict(int)
    for i in range(0, len(s) - 2, 3): c[s[i] >> 4, s[i + 1] >> 4, s[i + 2] >> 4] += 1
    n = sum(c.values()) or 1
    return sum(sorted(c.values())[-6:]) / n


def look(page):
    page.remove_rotation() if page.rotation else None
    W, H = page.rect.width, page.rect.height; area = W * H or 1
    words = [w for w in page.get_text("words") if w[4].strip()]; lines = lines_of(page)
    try: draws = page.get_drawings()
    except Exception: draws = []
    n = len(draws)
    size = st.median([l["size"] for l in lines for _ in range(1 + len(l["text"]) // 10)]) if lines else 10
    tabs = drawn_tables(page, n)
    ax = axes(words, W, H); mk, curvy = marks(draws[:6000], W, H, words); mk += wedges(curvy, W, H, words)
    big = [l for l in lines if l["size"] >= 1.9 * size and l["size"] >= 16 and BIG.match(l["text"])]
    cap_t = [l for l in lines if CAP_T.match(l["text"])]; cap_f = [l for l in lines if CAP_F.match(l["text"])]
    # Bars that fill whole cells of a drawn grid are shading. A scale inside a full grid is a column of numbers.
    def inside(b, boxes): return any(abs(R(b) & t) > .7 * max(1, abs(R(b))) for t in boxes)
    chart = [m for m in mk]
    def framed(t): return any(m["kind"] in ("line", "pie") and abs(m["box"] & t["box"]) > .3 * min(abs(m["box"]), abs(t["box"])) or m["kind"] == "bars" and m.get("lying") and m["n"] >= 4 and inside(m["box"], [t["box"] + (-5, -5, 5, 5)]) for m in mk)
    ruled = [t for t in ruled_tables(draws[:6000], words, W, H) if not inside(t["box"], [g["box"] for g in tabs]) and not any(inside(g["box"], [t["box"]]) for g in tabs)]
    tabs += ruled
    if not tabs: tabs += tiled_tables(draws[:6000], words, W, H)
    frames = [t for t in tabs if framed(t)]; tabs = [t for t in tabs if t not in frames]
    grids = [t for t in tabs]
    figs = []
    if len(big) >= 2:
        b = R(big[0]["box"]); [b := b | l["box"] for l in big]
        figs.append(dict(kind="numbers", why=f"{len(big)} very large numbers", box=b + (-20, -20, 20, 40)))
    for m in chart:
        if m["kind"] == "bars" and inside(m["box"], [t["box"] for t in grids]): continue
        figs.append(m)
    for a in ax:
        if not inside(a["box"], [t["box"] for t in grids]): figs.append(a)
    al = aligned_tables([w for w in words if not inside(R(w[:4]), [t["box"] for t in grids + frames])], W)
    # Bars or a scale among aligned numbers mean a chart with printed labels, not a table.
    for t in al:
        hits = [f for f in figs if f["kind"] != "axis" and abs(R(f["box"]) & t["box"]) > .15 * min(abs(t["box"]), abs(R(f["box"])) or 1)]
        scales = [f for f in figs if f["kind"] == "axis" and inside(f["box"], [t["box"]])]
        if hits: t["dropped"] = "bars or lines run through it"
        elif scales and t["cols"] <= 2: t["dropped"] = "it is a scale"
        elif cap_f and not cap_t and any(0 < t["box"].y0 - c["box"].y0 < .3 * H for c in cap_f) and scales: t["dropped"] = "it sits under a figure caption"
        else: grids.append(t)
    figs = [f for f in figs if not (f["kind"] == "axis" and inside(f["box"], [t["box"] for t in grids]))]
    pics, flat_pics = 0, []
    for i in page.get_image_info():
        b = R(i["bbox"]) & page.rect; share = abs(b) / area if not b.is_empty else 0
        if share < .02: continue
        inner = sum(len(w[4]) for w in words if b.contains(R(w[:4])))
        if share > .85 and inner > 200: continue  # page background
        pics += share
        near_cap = any(-20 < b.y0 - c["box"].y1 < .25 * H or -20 < c["box"].y0 - b.y1 < 60 for c in cap_f)
        f = flatness(page, b)
        if near_cap and share > .03 and f > .6: figs.append(dict(kind="image", why="image under a figure caption", box=b))
        elif f > .8: flat_pics.append((b, share))
    if cap_f and not figs and (not grids and n > 15 or len(curvy) >= 3): figs.append(dict(kind="caption", why="figure caption with drawn shapes", box=cap_f[0]["box"]))
    vec = sum(min(abs(R(c[0])), area) for c in curvy) / area
    has_t, has_f = bool(grids), bool(figs)
    label = "both" if has_t and has_f else "table" if has_t else "figure" if has_f else "picture" if pics > .12 or vec > .08 else "text"
    # Doubt: evidence that is thin, or that points the other way.
    d = 0.0
    strong = {"pie", "image"} & {f["kind"] for f in figs} or len({f["kind"] for f in figs}) >= 2 or cap_f
    if has_f and not strong: d += .4
    if has_t and not any(t["why"].startswith("drawn") and t["rows"] >= 4 for t in grids): d += .4
    if has_t and has_f: d += .3
    if not has_t and not has_f: d += .3 * bool(big) + .4 * bool(flat_pics) + .3 * (len(curvy) >= 6) + .3 * (n > 40) + .2 * (label == "picture") + .3 * any("dropped" in t for t in al)
    if has_t and curvy and len(curvy) > 6: d += .2
    table_share = min(1, sum(abs(R(t["box"]) & page.rect) for t in grids) / area)
    box = lambda b: [round(v / s, 4) for v, s in zip(R(b) & page.rect, (W, H, W, H))]
    return dict(label=label, doubt=round(min(1, d), 2), words=len(words), drawings=n, pics=round(min(1, pics), 3), table_share=round(table_share, 3),
                regions=[dict(kind=("table" if x["kind"] == "table" else "figure"), why=x["why"], box=box(x["box"])) for x in grids + figs],
                dropped=[t["dropped"] for t in al if "dropped" in t] + ["grid is a chart frame"] * len(frames))
