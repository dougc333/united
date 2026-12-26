"""Figures of a page: box, picture and stored shapes of what is in the box, HTML of the figure, table from it, finished page. On the Claude plan, never an API key.

    python figures.py run LIST.csv      (rel_path,page; pages that opus_run.py has read)
    python figures.py report LIST.csv

The order of steps is that of geha/document_ingestion_workflow (chart crops, semantic HTML, visual check and correction; crawl_dir/src/pipeline/figure_segmentation.py),
with one thing added: the drawn shapes and their places are read from the PDF, so that a bar's length is measured and not guessed.

Nothing that opus_run.py wrote is changed. Everything a step makes stays in out_opus/<document>/page-001/figures/:
    found.json, boxes.png                       the boxes, and the page with them drawn in
    figure-1/crop.png, stored.json              what is in the box: the picture, and the words and shapes with their places
    figure-1/try-1.html, try-1.png, try-1.json  the HTML of the figure, a picture of that HTML, and the table with the check
    figure-1/figure.html, table.json            the version that was kept
    page.html, blocks.json, check.json          the finished page with the tables in the places of the figures
"""
import base64
import csv
import hashlib
import json
import re
import subprocess
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from html import escape as html_escape
from pathlib import Path

import opus_run as O
from page_html import CSS, body_html
from read_hard import finish, plain, tokens

_FILE = Path(__file__).with_name("figures_run.json").read_bytes()
O.RUN = {**O.RUN, **json.loads(_FILE)}
O.PROMPTS = "figures " + hashlib.sha256(_FILE).hexdigest()[:12]
TRIES = 2

INSIDE = """import json, sys, pymupdf
rel, page, out, boxes = sys.argv[1], int(sys.argv[2]), sys.argv[3], json.loads(sys.argv[4])
d = pymupdf.open(rel); d.select([page - 1]); p = d[0]; p.remove_rotation() if p.rotation else 0
hexa = lambda c: "#" + "".join(f"{round(v * 255):02x}" for v in c) if c else None
shapes = [s for s in p.get_drawings() if pymupdf.Rect(s["rect"]).intersects(p.rect) or s["rect"].width == 0 or s["rect"].height == 0]
full = []
for n, b in enumerate(boxes, 1):
    b = pymupdf.Rect(b) & p.rect
    # a shape that the box cuts through is taken in whole, unless it is a background far larger than the box
    for _ in range(3):
        for s in shapes:
            r = pymupdf.Rect(s["rect"])
            c = r & b
            if not c.is_empty and abs(r) and abs(c) > .5 * abs(r) and r.width < 1.25 * b.width and r.height < 1.25 * b.height: b |= r
    b = (b + (-3, -3, 3, 3)) & p.rect
    full.append(list(b))
    z = min(4, 1400 / max(b.width, b.height)); m = pymupdf.Matrix(z, z)
    p.get_pixmap(matrix=m, clip=b).save(f"{out}/figure-{n}/crop.png")
    at = lambda x, y: [round((x - b.x0) * z), round((y - b.y0) * z)]
    box = lambda r: at(r[0], r[1]) + at(r[2], r[3])
    lines = {}
    for w in p.get_text("words"):
        if b.contains(((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)): lines.setdefault(w[5:7], []).append(w)
    words = [{"text": " ".join(w[4] for w in l), "box": box([min(w[0] for w in l), min(w[1] for w in l), max(w[2] for w in l), max(w[3] for w in l)])} for l in lines.values()]
    kept, seen = [], set()
    for s in shapes:
        r = pymupdf.Rect(s["rect"])
        if not (r.x1 >= b.x0 and r.x0 <= b.x1 and r.y1 >= b.y0 and r.y0 <= b.y1) or abs(r) > .9 * abs(p.rect): continue
        i = s["items"]; one = {"fill": hexa(s.get("fill")), "line": hexa(s.get("color")), "box": box(r)}
        pts = [i[0][1]] + [q[-1] for q in i] if i and all(q[0] == "l" for q in i) else None
        if pts and len(pts) > 3 and not s.get("fill"): one["points"] = [at(q.x, q.y) for q in pts]
        k = json.dumps(one)
        if k in seen or one["fill"] is None and one["line"] is None: continue
        seen.add(k); kept.append({a: v for a, v in one.items() if v})
    json.dump({"box": list(b), "zoom": z, "words": words, "shapes": kept[:600], "shapes_in_all": len(kept)}, open(f"{out}/figure-{n}/stored.json", "w"), ensure_ascii=False)
for b in full: p.draw_rect(pymupdf.Rect(b), color=(1, 0, 0), width=1.5)
p.get_pixmap(dpi=110).save(out + "/boxes.png")
print(json.dumps(full))"""

SHOT = """import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    def shot(h, path=None):
        c = b.new_context(viewport={"width": 960, "height": h}, java_script_enabled=False, offline=True); g = c.new_page(); g.goto("file://" + sys.argv[1]); r = g.locator("body").bounding_box()
        if path: g.wait_for_timeout(300); g.screenshot(path=path)
        c.close(); return min(4000, int(r["y"] + r["height"]) + 24)
    shot(shot(700), sys.argv[2]); b.close()"""


def clean(h):
    """Only what draws: no scripts, handlers, outside addresses."""
    h = re.sub(r"(?is)<(script|style|iframe|object|embed|link|image|img)\b.*?(</\1>|/?>)", "", h)
    h = re.sub(r"""(?i)\s(on\w+|href|xlink:href|src)\s*=\s*('[^']*'|"[^"]*"|[^\s>]+)""", "", h)
    return re.sub(r"(?i)url\((?!#)[^)]*\)", "none", h)


def alone(h):
    return f"<!doctype html><html lang='en'><meta charset='utf-8'><style>{CSS} figure{{border:0;height:auto;margin:12px}}</style><body>{h}</body></html>"


def b64(f):
    return base64.b64encode(Path(f).read_bytes()).decode()


def stored_text(s):
    lines = ["Words [x1,y1,x2,y2]:"] + [f"{w['box']} {w['text']}" for w in s["words"]] + ["", "Shapes in drawing order (later ones lie on top) [x1,y1,x2,y2]:"]
    lines += [f"{x['box']}" + (f" filled {x['fill']}" if x.get("fill") else "") + (f" line {x['line']}" if x.get("line") else "") + (f" points {x['points']}" if x.get("points") else "") for x in s["shapes"]]
    if s["shapes_in_all"] > len(s["shapes"]):
        lines.append(f"({s['shapes_in_all'] - len(s['shapes'])} more shapes not listed)")
    return "\n".join(lines)


def missing(words, blocks):
    """Printed words of the figure that the table and its text do not have. Plain axis numbers are not counted."""
    even = lambda x: unicodedata.normalize("NFKC", x).casefold()  # noqa: E731
    have = {even(t) for t in tokens(" ".join((b.get("text") or "") + " " + " ".join(c for r in b.get("rows", []) for c in r) for b in blocks))}
    return [w["text"] for w in words if not re.fullmatch(r"[\s$%\d.,–-]+", w["text"]) and any(len(t) > 2 and even(t) not in have and even(t)[:-1] not in have for t in tokens(w["text"]))]


def as_picture(f, folder, s, state, why):
    """A figure that has no table: its cropped picture, and its stored words, kept by code."""
    words = " · ".join(w["text"] for w in s["words"])
    html = f'<figure><img alt="{html_escape(f.get("title") or f["kind"])}" style="max-width:100%" src="data:image/png;base64,{b64(folder / "crop.png")}"></figure>'
    return {**f, "folder": folder.name, "state": state, "why_state": why, "tries": len(list(folder.glob("try-*.json"))), "kept": 0, "serious": [], "words_missing": [], "html": html, "blocks": finish([{"type": "paragraph", "text": words}] if words else [])}


def one_figure(claude, f, folder):
    s = json.loads((folder / "stored.json").read_text())
    if f.get("type") == "diagram":
        return as_picture(f, folder, s, "diagram", "")
    if (folder / "not-converted.json").exists():
        return as_picture(f, folder, s, "not converted", json.loads((folder / "not-converted.json").read_text())["why"])
    crop, notes = b64(folder / "crop.png"), ""
    for n in range(1, TRIES + 1):
        js = folder / f"try-{n}.json"
        if js.exists():
            t = json.loads(js.read_text())
        else:
            t0 = time.time()
            said = f"Kind: {f['kind']}. Title: {f['title']}\n\n" + stored_text(s)
            v, a = claude.talk([crop], said + notes, "drawer", lambda v: "<figure" in v["html"], ("The figure:",))
            html = clean(v["html"])
            (folder / f"try-{n}.html").write_text(alone(html), encoding="utf-8")
            subprocess.run([sys.executable, "-c", SHOT, str(folder / f"try-{n}.html"), str(folder / f"try-{n}.png")], check=True, capture_output=True, timeout=120)
            v, b = claude.talk([crop], said + "\n\nThe HTML version:\n" + html + notes, "tabler", lambda v: v.get("converted") is False or any(x.get("rows") for x in v["blocks"]), ("The figure:",))
            if v.get("converted") is False:
                (folder / "not-converted.json").write_text(json.dumps({"why": str(v.get("why") or ""), "tokens": {"drawer": a, "tabler": b}}, ensure_ascii=False))
                return as_picture(f, folder, s, "not converted", str(v.get("why") or ""))
            blocks = finish(v["blocks"])
            gone = missing(s["words"], blocks)
            v, c = claude.talk([crop, b64(folder / f"try-{n}.png")], "The table made of it:\n" + plain(blocks), "checker", lambda v: v["html"] in ("ok", "wrong") and isinstance(v["issues"], list), ("The printed figure:", "The HTML version:"))
            t = {"html": html, "blocks": blocks, "check": v, "words_missing": gone, "tokens": {"drawer": a, "tabler": b, "checker": c}, "prompts": O.PROMPTS, "seconds": round(time.time() - t0)}
            js.write_text(json.dumps(t, ensure_ascii=False, indent=1))
        bad = [i for i in t["check"]["issues"] if i.get("serious")]
        if not bad and not t["words_missing"]:
            break
        notes = "\n\nYour earlier version:\n" + t["html"] + "\n" + plain(t["blocks"]) + "\nA reviewer remarked the following. They can be mistaken: look at the picture for each one.\n" + "\n".join(
            [f"- {i.get('where')}: {i.get('why')} Printed: {i.get('printed')!r}. Shown: {i.get('shown')!r}" for i in t["check"]["issues"]] + ([f"- printed words that are not in the table or its text: {t['words_missing'][:20]}"] if t["words_missing"] else []))
    tries = [json.loads(x.read_text()) for x in sorted(folder.glob("try-*.json"))]
    k = min(range(len(tries)), key=lambda i: (sum(bool(x.get("serious")) for x in tries[i]["check"]["issues"]), len(tries[i]["words_missing"]), -i))
    t = tries[k]
    (folder / "figure.html").write_text(alone(t["html"]), encoding="utf-8")
    (folder / "table.json").write_text(json.dumps(t["blocks"], ensure_ascii=False, indent=1))
    left = [x for x in t["check"]["issues"] if x.get("serious") and x.get("where") == "table"]
    if left:
        return {**as_picture(f, folder, s, "not converted", "still wrong after the correction: " + str(left[0].get("why"))), "serious": left}
    return {**f, "folder": folder.name, "state": "converted", "tries": len(tries), "kept": k + 1, "serious": [x for x in t["check"]["issues"] if x.get("serious")], "words_missing": t["words_missing"], "html": t["html"], "blocks": t["blocks"]}


def one_page(claude, r):
    folder = r["folder"] / "figures"
    folder.mkdir(exist_ok=True)
    blocks = json.loads((r["folder"] / "blocks.json").read_text())
    pdf = O.PDFS.parent / r["rel_path"]
    if not (folder / "found.json").exists():
        images, st = O.pictures(r["rel_path"], r["page"])
        head = base64.b64decode(images[0][:64])
        size = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
        v, spent = claude.talk(images, f"The first picture is {size[0]} x {size[1]} pixels.\n\nThe text version:\n" + plain(blocks), "finder", lambda v: all(len(f["box"]) == 4 for f in v["figures"]))
        for n, f in enumerate(v["figures"], 1):
            f["box"] = [f["box"][i] * st["size"][i % 2] / size[i % 2] for i in range(4)]
            (folder / f"figure-{n}").mkdir(exist_ok=True)
        full = subprocess.run([sys.executable, "-c", INSIDE, str(pdf), str(r["page"]), str(folder), json.dumps([f["box"] for f in v["figures"]])], capture_output=True, text=True, check=True).stdout
        for f, b in zip(v["figures"], json.loads(full.strip().splitlines()[-1])):
            f["model_box"], f["box"] = f["box"], b
        (folder / "found.json").write_text(json.dumps({**v, "tokens": spent}, ensure_ascii=False, indent=1))
    figs = json.loads((folder / "found.json").read_text())["figures"]
    done = [one_figure(claude, f, folder / f"figure-{n}") for n, f in enumerate(figs, 1)]
    # the blocks of the page that stand in a figure's box give way to the figure
    inside = lambda b, f: b.get("box") and f["box"][0] - 2 <= (b["box"][0] + b["box"][2]) / 2 <= f["box"][2] + 2 and f["box"][1] - 2 <= (b["box"][1] + b["box"][3]) / 2 <= f["box"][3] + 2  # noqa: E731
    small = lambda h: f'<div style="zoom:.85">{h}</div>'  # noqa: E731  drawn 900 wide, the page is 820
    feet = {b["text"] for b in blocks if b["type"] == "footer"}
    for f in done:
        f["blocks"] = [b for b in f["blocks"] if b.get("text") not in feet]  # the page number stands at the foot already
    parts, new, run, placed = [], [], [], set()
    for b in blocks:
        k = next((k for k, f in enumerate(done) if b["type"] != "footer" and inside(b, f)), None)
        if k is None:
            run.append(b)
            new.append(b)
        elif k not in placed:
            placed.add(k)
            parts += [body_html(run), small(done[k]["html"]), body_html(done[k]["blocks"])]
            new += [{**x, "id": f"f{k + 1}{x['id']}", "from_figure": k + 1} for x in done[k]["blocks"]]
            run = []
    parts.append(body_html(run))
    for k, f in enumerate(done):
        if k not in placed:
            parts += [small(f["html"]), body_html(f["blocks"])]
            new += [{**x, "id": f"f{k + 1}{x['id']}", "from_figure": k + 1} for x in f["blocks"]]
    (folder / "page.html").write_text(f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{r['folder'].parent.name} page {r['page']}</title><style>{CSS} figure{{border:0;height:auto}}</style></head><body><article>" + "\n".join(parts) + "</article></body></html>", encoding="utf-8")
    (folder / "blocks.json").write_text(json.dumps(new, ensure_ascii=False))
    (folder / "check.json").write_text(json.dumps([{k: v for k, v in f.items() if k not in ("html", "blocks")} for f in done], ensure_ascii=False, indent=1))


def check_again(file):
    """New pictures of the HTML and a new check for figures that are done; the HTML and the tables stay."""
    claude = O.Claude()
    for r in rows_of(file):
        for folder in sorted((r["folder"] / "figures").glob("figure-*")):
            s = json.loads((folder / "stored.json").read_text())
            for js in sorted(folder.glob("try-*.json")):
                t, png = json.loads(js.read_text()), js.with_suffix(".png")
                subprocess.run([sys.executable, "-c", SHOT, str(js.with_suffix(".html")), str(png)], check=True, capture_output=True, timeout=120)
                v, c = claude.talk([b64(folder / "crop.png"), b64(png)], "The table made of it:\n" + plain(t["blocks"]), "checker", lambda v: v["html"] in ("ok", "wrong") and isinstance(v["issues"], list), ("The printed figure:", "The HTML version:"))
                t.update(check=v, words_missing=missing(s["words"], t["blocks"]))
                t["tokens"]["checker"] = c
                js.write_text(json.dumps(t, ensure_ascii=False, indent=1))
        one_page(claude, r)
    print(f"plan at {claude.used:.0%}")


def rows_of(file):
    return O.pages_of(file)


def run(file):
    claude = O.Claude()

    def go(r):
        try:
            one_page(claude, r)
            return None
        except O.PlanUsed as e:
            return f"stopped: {e}"
        except Exception as e:  # noqa: BLE001
            return f"{type(e).__name__}: {str(e)[:300]}"
    t0 = time.time()
    rows = rows_of(file)
    with ThreadPoolExecutor(6) as ex:
        for r, e in zip(rows, ex.map(go, rows)):
            print(r["folder"].parent.name[:40], r["page"], e or "done", flush=True)
    print(f"{time.time() - t0:.0f} s, plan at {claude.used:.0%} of the 5 hours (from {claude.first or 0:.0%}), {claude.week:.0%} of the week")


def report(file):
    states = {}
    for r in rows_of(file):
        f = r["folder"] / "figures/check.json"
        for x in json.loads(f.read_text()) if f.exists() else []:
            states[x.get("state")] = states.get(x.get("state"), 0) + 1
    print("figures:", states)
    for r in rows_of(file):
        f = r["folder"] / "figures/check.json"
        for x in json.loads(f.read_text()) if f.exists() else []:
            print(r["folder"].parent.name[:34], r["page"], x["folder"], x["kind"], "|", x.get("state"), x.get("why_state", "")[:120], "| lost before:", x["lost"], "| tries", x["tries"], "kept", x["kept"], "| serious left:", [i.get("why") for i in x["serious"]], "| words missing:", x["words_missing"][:4])


if __name__ == "__main__":
    {"run": run, "report": report, "check": check_again}[sys.argv[1]](sys.argv[2])
