"""synthetic_errors_dataflywheel.md: what damage.py did to each dev and test page, with a red box on the PDF picture around each error. No model.

    /Users/dc/geha/.venv/bin/python synthetic_errors.py     writes synthetic_errors_dataflywheel.md and synthetic_errors/ (pictures, index.html)

The steps of damage.py are taken again with the same draws, and the result has to equal the packed page, or this stops.
"""
import collections as C, copy, difflib, html, io, json, random, re, sys, zipfile
from multiprocessing import Pool
from pathlib import Path
import pymupdf
from PIL import Image, ImageDraw, ImageFont
import damage
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / "colab"))
import pictures, task
OUT, PLAN = HERE / "synthetic_errors", Path("/Users/dc/plan_united/out_batch2"); pymupdf.TOOLS.mupdf_display_errors(False)
MARKS = ("<<", "^^")
STEPS, ZIP, SIZE = (1, 2, 2, 3), HERE / "colab/rounds.zip", (1300, 72)  # round 1; review2.py sets those of round 2
SAY = {"merge columns": "two columns were run together", "split column": "one column was cut into two", "shift column": "part of a column was moved by one row", "merge rows": "two rows were run together", "swap cells": "two cells were swapped", "as text": "the table was turned into loose lines of text"}


def tables(blocks, rng):
    """damage.tables step by step, with the same draws. src holds for each cell of the draft the cells of the right answer it came from."""
    blocks = copy.deepcopy(blocks); src = [[[{(i, r, c)} for c in range(len(row))] for r, row in enumerate(b["rows"])] if b["type"] == "table" else None for i, b in enumerate(blocks)]; done = []
    for _ in range(rng.choice(STEPS)):
        i = rng.choice([i for i, b in enumerate(blocks) if b["type"] == "table"] or [-1])
        if i < 0: break
        t = blocks[i]; rows = t["rows"]; s = src[i]; n, m = len(rows), len(rows[0]); join = lambda a, b: " ".join(x for x in (a, b) if x and x not in MARKS); hit, was = set(), copy.deepcopy(rows)
        how = rng.choice(("merge columns", "split column", "shift column", "merge rows", "swap cells", "as text"))
        if how == "merge columns" and m > 2: j = rng.randrange(m - 1); hit = [x[j] | x[j + 1] for x in s]; t["rows"] = [r[:j] + [join(r[j], r[j + 1])] + r[j + 2:] for r in rows]; src[i] = [x[:j] + [x[j] | x[j + 1]] + x[j + 2:] for x in s]
        elif how == "split column":
            j = rng.randrange(m); at = rng.uniform(.3, .7); new = []; hit = [x[j] for x in s]
            for r in rows: w = r[j].split() if r[j] not in MARKS else []; k = round(len(w) * at); new.append(r[:j] + [" ".join(w[:k]), " ".join(w[k:])] + r[j + 1:])
            t["rows"] = new; src[i] = [x[:j] + [x[j], x[j]] + x[j + 1:] for x in s]
        elif how == "shift column" and n > 3:
            j, a = rng.randrange(m), rng.randrange(1, n - 1); col = [r[j] for r in rows]; old, sc = col, [x[j] for x in s]; f = (lambda c, e: c[:a] + [e] + c[a:-1]) if not col[-1] else (lambda c, e: c[:a] + c[a + 1:] + [c[a]]); col, sn = f(col, ""), f(sc, set())
            for r, c in zip(rows, col): r[j] = c
            hit = [x for x, u, v in zip(sc, old, col) if u != v]
            for x, y in zip(s, sn): x[j] = y
        elif how == "merge rows" and n > 2:
            a = rng.randrange(1, n - 1); t["rows"] = rows[:a] + [[join(x, y) for x, y in zip(rows[a], rows[a + 1])]] + rows[a + 2:]; hit = s[a] + s[a + 1]; src[i] = s[:a] + [[x | y for x, y in zip(s[a], s[a + 1])]] + s[a + 2:]
        elif how == "swap cells" and n > 2:
            a = rng.randrange(1, n - 1); j = rng.randrange(m); hit = [s[a][j], s[a + 1][j]] if rows[a][j] != rows[a + 1][j] else []; rows[a][j], rows[a + 1][j] = rows[a + 1][j], rows[a][j]; s[a][j], s[a + 1][j] = s[a + 1][j], s[a][j]
        elif how == "as text" and rng.random() < .5:
            blocks[i:i + 1] = [{"type": "paragraph", "text": " ".join(c for c in r if c not in (*MARKS, ""))} for r in rows]; hit = [c for x in s for c in x]; src[i:i + 1] = [None] * len(rows)
        else: continue
        if how == "as text": before, after = rows[:6], [[b["text"]] for b in blocks[i:i + min(6, n)]]
        elif how == "merge rows": before, after = [rows[0], *rows[a:a + 2]], [rows[0], t["rows"][a]]
        elif how == "swap cells": before, after = [was[0], *was[a:a + 2]], [rows[0], *rows[a:a + 2]]
        elif how == "shift column": k = max(1, a if col[a] != was[a][j] else a + 1); before, after = [was[0], *was[k:k + 5]], [rows[0], *rows[k:k + 5]]
        else: before, after = rows[:6], t["rows"][:6]
        done.append({"how": how, "cells": sorted(set().union(*hit)) if hit else [], "before": copy.deepcopy(before), "after": copy.deepcopy(after)})
    return blocks, done


def trace(p, stored, right):
    """What was done to one packed page. Raises when the steps don't give exactly the packed draft and stored words."""
    rng = random.Random("flywheel " + p["key"]); has = any(b["type"] == "table" for b in right); kinds = {k: v for k, v in damage.KINDS.items() if has or k not in ("table", "both")}
    kind = rng.choices(list(kinds), kinds.values())[0]; assert kind == p["kind"]; draft, out = copy.deepcopy(right), {"steps": [], "gone": [], "twice": "", "garbled": []}
    if kind in ("table", "both"):
        for _ in range(20):
            draft, out["steps"] = tables(right, rng)
            if out["steps"]: break
    if kind in ("words", "both"):
        words = stored.split(); gone = set()
        for _ in range(rng.randint(1, 3)):
            if len(words) > 20: a = rng.randrange(len(words) - 8); gone |= set(words[a:a + rng.randint(3, 8)])
        twice = rng.choice(words) if words else ""
        stored = "\n".join(" ".join(w for w in l.split() if w not in gone) for l in stored.split("\n"))
        draft = damage.change(draft, lambda t: " ".join(w + " " + w if w == twice else w for w in t.split() if w not in gone)); out["gone"], out["twice"] = sorted(gone), "" if twice in gone else twice
    if kind == "garbled":  # which words were hit depends on Python's order of a set, so it is read from the packed page instead
        a, b = stored.split(), p["stored"].split(); assert len(a) == len(b); out["garbled"] = sorted({x for x, y in zip(a, b) if x != y})
    elif kind == "scan": assert not p["stored"] and not p["draft"]
    else: assert draft == p["draft"], "draft"; assert stored == p["stored"], "stored words"
    return out


norm = lambda t: re.sub(r"\W|_", "", t).casefold()


def grid(page, rows, box):
    """{(row, column): Rect} of the cells of a table of the right answer, and the share of filled cells that were found by their text."""
    clip = pymupdf.Rect(box) + (-3, -3, 3, 3); found = []
    for t in page.find_tables(clip=clip).tables:
        for c in t.cells: found.append((pymupdf.Rect(c), norm(page.get_textbox(pymupdf.Rect(c) + (1, 1, -1, -1)))))
    found = [f for f in found if f[1]]; found.sort(key=lambda f: (round(f[0].y0), f[0].x0))
    cells = [(i, j) for i, r in enumerate(rows) for j, c in enumerate(r) if c not in MARKS and norm(c)]; at = {}
    a, b = [norm(rows[i][j]) for i, j in cells], [f[1] for f in found]
    for x, y, n in difflib.SequenceMatcher(None, a, b, False).get_matching_blocks():
        for k in range(n): at[cells[x + k]] = found[y + k][0]
    words = [w for w in page.get_text("words") if pymupdf.Rect(w[:4]).intersects(clip)]; flat = [(norm(w[4]), pymupdf.Rect(w[:4])) for w in words if norm(w[4])]
    share = len(at) / max(1, len(cells))
    X = C.defaultdict(list); Y = C.defaultdict(list)
    for (i, j), r in at.items(): X[j].append(r); Y[i].append(r)
    for i, j in cells:  # not found as a drawn cell: its words, near its row or column
        if (i, j) in at: continue
        want = [w for w in map(norm, rows[i][j].split()) if w]; best = None
        for k in range(len(flat) - len(want) + 1):
            if [w for w, _ in flat[k:k + len(want)]] == want:
                r = pymupdf.Rect(flat[k][1])
                for _, q in flat[k + 1:k + len(want)]: r |= q
                off = (min(abs(r.x0 - q.x0) for q in X[j]) if X[j] else 0) + (min(abs(r.y0 - q.y0) for q in Y[i]) if Y[i] else 0)
                if best is None or off < best[0]: best = off, r
        if best: at[i, j] = best[1]; share += 1 / len(cells)
    return at, share


def spots(cells, right, grids):
    """Boxes for the touched cells: per table, neighbours in one column or row become one box."""
    out, lost = [], []
    for b in sorted({c[0] for c in cells}):
        at = grids[b][0]; rows = right[b]["rows"]; mine = {(i, j) for q, i, j in cells if q == b}
        for i, j in list(mine):  # a merged cell stands for the cell it belongs to
            while rows[i][j] in MARKS and (i, j) not in at and (i or j): i, j = (i, j - 1) if rows[i][j] == "<<" and j else (i - 1, j) if i else (i, j - 1)
            mine.add((i, j))
        have = [at[c] for c in sorted(mine) if c in at]; lost += [(b, i, j) for i, j in mine if (i, j) not in at and rows[i][j] not in (*MARKS, "")]; out += have
    return join(out), lost


def join(rects, gap=4):
    rects = [pymupdf.Rect(r) for r in rects]; again = True
    while again:
        again = False
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                a, b = rects[i], rects[j]; u = a | b
                same = abs(a.y0 - b.y0) < gap and abs(a.y1 - b.y1) < gap and max(a.x0, b.x0) - min(a.x1, b.x1) < gap or abs(a.x0 - b.x0) < gap and abs(a.x1 - b.x1) < gap and max(a.y0, b.y0) - min(a.y1, b.y1) < gap
                if same or a.contains(b) or b.contains(a): rects[i] = u; del rects[j]; again = True; break
            if again: break
    return rects


KINDS = {"table": "Table cells, columns or rows moved", "both": "Table and words", "words": "Words missing or doubled", "garbled": "Garbled letters", "scan": "No stored text, picture only"}
REAL = {"table": 1634, "both": 290, "words": 168, "garbled": 928, "scan": 140, "other": 223}  # design.md section 5


def one(j):
    """The picture with its boxes, and the errors in words: [(title, before, after)]."""
    p, rel = j; doc, n = p["key"].rsplit("/page-", 1)
    with pymupdf.open(HERE.parent / rel) as d:
        page = d[int(n) - 1]
        if page.rotation: page.remove_rotation()
        t = trace(p, page.get_text(), p["answer"])
        with zipfile.ZipFile(ZIP) as z: im = Image.open(io.BytesIO(z.read(f"work/pictures/{p['file']}.jpg"))).convert("RGB")
        im.thumbnail((SIZE[0], SIZE[0])); k = im.width / page.rect.width; words = page.get_text("words"); errors, lost = [], 0
        if t["steps"]:
            raw = [b for b in json.loads((PLAN / p["key"] / "blocks.json").read_text()) if b.get("type") == "table"]; at = [i for i, b in enumerate(p["answer"]) if b["type"] == "table"]; assert len(raw) == len(at)
            grids = {i: grid(page, p["answer"][i]["rows"], b["box"]) for i, b in zip(at, raw)}
        for s in t["steps"]:
            if not s["cells"] or s["before"] == s["after"] and s["how"] != "split column": continue
            boxes, gone = spots(s["cells"], p["answer"], grids); lost += len(gone); errors.append([SAY[s["how"]], boxes, s["before"], s["after"]])
        def marked(hit):
            out = []
            for w in words:
                if w[4] not in hit: continue
                r = pymupdf.Rect(w[:4])
                if out and out[-1][1] == w[5:7] and out[-1][2] == w[7] - 1: out[-1][0] |= r; out[-1][2] = w[7]
                else: out.append([r, w[5:7], w[7]])
            return [r for r, *_ in out]
        some = lambda ws: " ".join(ws[:25]) + (f" and {len(ws) - 25} more" if len(ws) > 25 else "")
        if t["gone"]: errors.append(["these words were removed everywhere on the page: " + some(t["gone"]), marked(set(t["gone"])), None, None])
        if t["twice"]: errors.append(["this word was written twice each time: " + t["twice"], marked({t["twice"]}), None, None])
        if t["garbled"]:
            a, b = page.get_text().split(), p["stored"].split(); i = next(i for i, (x, y) in enumerate(zip(a, b)) if x != y)
            errors.append([f"{len(t['garbled'])} different words were turned into unreadable signs", marked(set(t["garbled"])), [[" ".join(a[i:i + 15])]], [[re.sub(r"[\ufffd\ue000-\uf8ff]", "\ufffd", " ".join(b[i:i + 15]))]]])
        if p["kind"] == "scan": errors.append(["all stored words and the whole draft were removed, so the model has only the picture", [page.rect + (4, 4, -4, -4)], None, None])
        draw = ImageDraw.Draw(im); font = ImageFont.load_default(20)
        for i, (_, boxes, *_) in enumerate(errors, 1):
            for b in boxes:
                q = [max(1, (b.x0 - page.rect.x0) * k - 3), max(1, (b.y0 - page.rect.y0) * k - 3), min(im.width - 2, (b.x1 - page.rect.x0) * k + 3), min(im.height - 2, (b.y1 - page.rect.y0) * k + 3)]
                draw.rectangle(q, outline="#e00000", width=3)
            if len(errors) > 1:
                for b in boxes[:1]: x, y = max(0, (b.x0 - page.rect.x0) * k - 3 - 24 * ((i - 1) % 2)), max(0, (b.y0 - page.rect.y0) * k - 25); draw.rectangle([x, y, x + 22, y + 24], fill="#e00000"); draw.text((x + 5, y), str(i), fill="white", font=font)
        im.save(OUT / f"{p['file']}.jpg", quality=SIZE[1])
    return {"key": p["key"], "file": p["file"], "kind": p["kind"], "name": Path(rel).name, "page": int(n), "lost": lost, "nobox": sum(not e[1] for e in errors), "errors": [[e[0], e[2], e[3]] for e in errors]}


def chart(count):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    ks = list(KINDS) + ["other"]; names = list(KINDS.values()) + ["Other mixed causes"]; fig, ax = plt.subplots(figsize=(9, 5.4), dpi=160, facecolor="#ffffff"); ax.set_facecolor("#ffffff")
    for i, (s, c, label) in enumerate((("dev", "#257de0", "Dev, damaged (88 pages)"), ("test", "#f47230", "Test, damaged (158 pages)"), ("real", "#00b894", "Real hard pages (3,383)"))):
        v = [100 * count[s].get(k, 0) / sum(count[s].values()) for k in ks]; y = [j + (i - 1) * .27 for j in range(len(ks))]; ax.barh(y, v, .24, color=c, label=label)
        for a, b in zip(y, v): ax.text(b + .6, a, f"{b:.0f}%", va="center", fontsize=9, color="#191919")
    ax.set_yticks(range(len(ks)), names, fontsize=10); ax.invert_yaxis(); ax.set_xlim(0, 65); ax.set_xticks([]); ax.tick_params(length=0); ax.spines[:].set_visible(False)
    ax.set_title("Pages by kind of error, as a share of each set", loc="left", fontsize=12); ax.legend(frameon=False, loc="lower right", fontsize=10); fig.tight_layout(); fig.savefig(OUT / "chart.png"); plt.close(fig)


cut = lambda c: " ".join(c.split()) if len(" ".join(c.split())) <= 90 else " ".join(c.split())[:88] + "…"
pipe = lambda c: re.sub(r"([\\`*_\[\]<>|~$])", r"\\\1", cut(c))


def md_table(rows):
    w = max(map(len, rows)); rows = [list(r) + [""] * (w - len(r)) for r in rows]
    return "\n".join(["|" + " |" * w, "|" + "---|" * w] + ["| " + " | ".join(map(pipe, r)) + " |" for r in rows])


def html_table(rows): return "<div class=scroll><table>" + "".join("<tr>" + "".join(f"<td>{html.escape(cut(c))}</td>" for c in r) + "</tr>" for r in rows) + "</table></div>"


HOW = ["**The red boxes mark where I changed what the model gets beside the picture.** The PDF and its picture are not damaged. The boxes are only in this file; the model never sees them.",
    "How the errors are made (`dataflywheel/damage.py`, no model):",
    "1. **Pick pages with a known answer.** Two unrelated readers, the lines drawn in the PDF and Docling, gave the same table. That table counts as the right answer.\n2. **Draw a kind of damage at random for each page:** table 58%, garbled letters 14%, table and words 12%, words 8%, picture only 8%.\n3. **Damage a copy of the draft and of the stored words.** A table gets one to three of these: two columns run together, a column cut in two, part of a column moved by a row, two rows run together, two cells swapped, or the table turned into loose text.\n4. **Give the model the damaged copy with the clean picture,** and compare its tables with the right answer.",
    "The errors on a page are numbered in the order they were made, and each one starts from the result of the one before. So “Before” is the right answer for error 1 only. The tables below show only the rows around an error, at most six, and long cells are cut off with “…”. `<<` stands for a cell merged with the one on its left, `^^` with the one above."]


def main():
    OUT.mkdir(exist_ok=True); rel = {f"{d}/page-{p:03d}": r for v in json.loads((HERE / "exp1.json").read_text()).values() for d, p, r, _ in v}
    with zipfile.ZipFile(HERE / "colab/rounds.zip") as z: sets = {s: [json.loads(l) for l in z.read(f"work/{s}_exact.jsonl").splitlines()] for s in ("dev", "test")}
    count = {s: dict(C.Counter(p["kind"] for p in v)) for s, v in sets.items()} | {"real": REAL}; chart(count)
    with Pool(8) as pool: got = {s: pool.map(one, [(p, rel[p["key"]]) for p in v], 2) for s, v in sets.items()}
    md = ["# Synthetic errors in the data flywheel", *HOW, "## How often each kind occurs", "![Share of pages by kind of error for dev, test and the real hard pages](synthetic_errors/chart.png)"]
    where = pictures.pack([OUT / f"{r['file']}.jpg" for v in got.values() for r in v], OUT, 16)
    share = lambda s, k: f"{count[s].get(k, 0):,} ({100 * count[s].get(k, 0) / sum(count[s].values()):.0f}%)"
    counts = [["Kind", "Dev (88)", "Test (158)", "Real hard pages (3,383)"]] + [[n, *(share(s, k) for s in ("dev", "test", "real"))] for k, n in {**KINDS, "other": "Other mixed causes"}.items()]
    md += ["| " + " | ".join(counts[0]) + " |\n|---|---|---|---|\n" + "\n".join("| " + " | ".join(r) + " |" for r in counts[1:]), "Most of the real pages with garbled letters only have symbols that the code does not know, such as a wheelchair."]
    ht = ["".join(f"<p>{x}</p>" if x[:2] != "1." else "<ol>" + "".join(f"<li>{l[3:]}</li>" for l in x.split("\n")) + "</ol>" for x in (re.sub(r"`(.+?)`", r"<code>\1</code>", re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(h))) for h in HOW)), '<h2 id="counts">How often each kind occurs</h2><img class=chart src="chart.png" width=1440 height=864 alt="Share of pages by kind of error for dev, test and the real hard pages">', html_table(counts), f"<p>{md[-1]}</p>"]
    for s, title, note in (("dev", "Dev pages (88)", "These pages are used to improve the harness."), ("test", "Test pages (158)", "These pages are for your review only. Please keep what you notice here out of the harness, so that the test error rate stays fair.")):
        md += [f"## {title}", note]; ht += [f'<h2 id="{s}">{title}</h2><p>{note}</p>']
        for n, r in enumerate(got[s], 1):
            head = f"{s.capitalize()} {n}: {r['name']}, page {r['page']}"; md += [f"### {head}", f"**Kind:** {KINDS[r['kind']]}", f"![{s} page {n} with red boxes](synthetic_errors/{r['file']}.jpg)"]
            body = []
            if not r["errors"]: md.append("The drawn change made no difference here, so the draft is still right."); body.append("<p>The drawn change made no difference here, so the draft is still right.</p>")
            for i, (what, a, b) in enumerate(r["errors"], 1):
                md.append(f"**Error {i}:** {re.sub(r'([\\`*_<>|~$])', r'\\\1', what)}"); body.append(f"<h4>Error {i}: {html.escape(what)}</h4>")
                if a: md += ["Before:", md_table(a), "After:", md_table(b)]; body.append(f"<p>Before:</p>{html_table(a)}<p>After:</p>{html_table(b)}")
            if r["lost"]: x = f"{r['lost']} changed {'cell' if r['lost'] == 1 else 'cells'} could not be placed on the picture, so {'it has' if r['lost'] == 1 else 'they have'} no box."; md.append(x); body.append(f"<p>{x}</p>")
            ht.append(f'<section><h3>{html.escape(head)}</h3><p><b>Kind:</b> {KINDS[r["kind"]]}</p><div class=two><button class=pic aria-label="Make the picture larger or smaller"><img data-file="{r["file"]}" data-part="{where[r["file"]][0]}" width={where[r["file"]][1]} height={where[r["file"]][2]} alt="PDF page with red boxes"></button><div>{"".join(body)}</div></div></section>')
    (HERE / "synthetic_errors_dataflywheel.md").write_text("\n\n".join(md) + "\n")
    (OUT / "index.html").write_text("""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Synthetic errors in the data flywheel</title>
<meta name="claude:search" content="A long illustrated list of PDF pages with red boxes around errors that a program put into their table drafts, each with the right and the damaged table, and a bar chart of the kinds of error for dev, test and real hard pages.">
<meta name="viewport" content="width=device-width,initial-scale=1"><style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#171513);--ink:light-dark(#171513,#f1ede6);--line:light-dark(#a8a29a,#5c564e)}:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}body{margin:0 auto;max-width:1400px;padding:24px 16px;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif;overflow-x:clip}h1{font-size:34px;line-height:1.1;margin:0 0 12px}h2{margin-top:40px}h3{font-size:18px;margin:0 0 6px;overflow-wrap:anywhere}h4{margin:14px 0 4px;overflow-wrap:anywhere}p,li{max-width:75ch}a{color:inherit}nav{display:flex;gap:18px;flex-wrap:wrap}nav a{padding:10px 0}
section{border-top:1px solid var(--line);padding:20px 0;content-visibility:auto;contain-intrinsic-size:auto 900px}.two{display:grid;grid-template-columns:1fr 1fr;gap:20px;align-items:start}img{width:100%;height:auto;display:block}.pic{padding:0;border:1px solid var(--line);background:none;cursor:zoom-in;width:100%}.big{grid-template-columns:minmax(0,1fr)}.big .pic{cursor:zoom-out}:focus-visible{outline:3px solid #e00000}.chart{max-width:900px}.scroll{overflow-x:auto}table{border-collapse:collapse;font-size:14px}td{border:1px solid var(--line);padding:4px 8px;vertical-align:top}@media(max-width:760px){.two{grid-template-columns:minmax(0,1fr)}}
</style></head><body><h1>Synthetic errors in the data flywheel</h1><nav><a href="#counts">Counts</a><a href="#dev">Dev pages</a><a href="#test">Test pages</a></nav>""" + "\n".join(ht).replace("\ufffd", "&#xFFFD;") + "<script>{" + pictures.SCRIPT + """const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){io.unobserve(e.target);show(e.target)}}),{rootMargin:'800px'});document.querySelectorAll('img[data-file]').forEach(i=>io.observe(i));document.querySelectorAll('.pic').forEach(b=>b.onclick=()=>b.closest('.two').classList.toggle('big'))}</script></body></html>""")
    for s, v in got.items(): print(s, len(v), "pages;", sum(len(r["errors"]) for r in v), "errors;", sum(r["lost"] for r in v), "cells without a box on", sum(r["lost"] > 0 for r in v), "pages;", sum(r["nobox"] for r in v), "errors without any box;", sum(not r["errors"] for r in v), "pages still right")


if __name__ == "__main__": main()
