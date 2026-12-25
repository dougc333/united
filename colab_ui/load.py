"""Put a set of Colab results into the review page.

    /Users/dc/geha/.venv/bin/python load.py test incoming/test/results_test.tar.gz
    /Users/dc/geha/.venv/bin/python load.py full ~/Downloads/results_full.tar.gz

For each page it writes data/<set>/<document>/page-NNN/: source.png (the PDF page), before.html (what our code made, before the
model on Colab saw it), after.html (what came back), nous.html (the Nous result, test pages only) and detail.json (the model's edits).
"before" is not in the results file. It is made again with the code that was sent to Colab, taken from united_colab.zip.
Run it again with a newer file at any time: reviews are kept in reviews/<set>.json, which this never touches.
Reads /Users/dc/plan_united and /Users/dc/united/pdfs; changes nothing there.
"""
import collections, json, os, re, shutil, sqlite3, sys, tarfile, tempfile, time, unicodedata, zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ZIP = Path(os.environ.get("COLAB_ZIP", "/Users/dc/plan_united/colab/united_colab.zip"))
UNITED = HERE.parent


def grid(table):
    """(rows, columns, merged cells) with colspan and rowspan counted."""
    taken, wide, merged, rows = set(), 0, 0, list(table.iter("tr"))
    for i, tr in enumerate(rows):
        j = 0
        for c in tr:
            if c.tag not in ("td", "th"): continue
            while (i, j) in taken: j += 1
            w, h = int(c.get("colspan") or 1), int(c.get("rowspan") or 1)
            merged += w > 1 or h > 1
            taken |= {(i + y, j + x) for y in range(h) for x in range(w)}
            j += w; wide = max(wide, j)
    return [len(rows), wide, merged]


def tokens(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text))


def not_printed(path, printed):
    """Words and codes in this version that the PDF's own text doesn't have, and printed numbers this version lacks.
    None when the PDF has too little text of its own to say (a scan, or words inside a picture)."""
    from lxml import html
    mine = tokens(" ".join(html.document_fromstring(path.read_text(encoding="utf-8")).find(".//article").itertext()))
    have, whole = {t.lower() for p in printed for t in tokens(p)}, [("".join(tokens(p))).lower() for p in printed]
    latin = lambda t: all(c <= "\u024f" or "\u1e00" <= c <= "\u1eff" for c in t)  # other scripts are stored in too many ways to compare
    bad = [t for t in mine if latin(t) and t.lower() not in have and not (len(t) > 3 and any(t.lower() in w for w in whole))]
    if len(bad) > 0.4 * max(1, len(mine)): return None
    lower = {t.lower() for t in mine}; joined = "".join(mine).lower()
    lacks = [t for t in dict.fromkeys(tokens(printed[0])) if latin(t) and any(c.isdigit() for c in t) and t.lower() not in lower and not (len(t) > 3 and t.lower() in joined)]
    return {"extra": list(dict.fromkeys(bad)), "lacks": lacks}


def facts(path):
    """What is needed to compare two versions: the blocks, every table cell, and the shape of each table."""
    from lxml import html
    root = html.document_fromstring(path.read_text(encoding="utf-8"))
    article = root.find(".//article")
    say = lambda e: " ".join("".join(e.itertext()).split())
    tables = list(article.iter("table"))
    return {"blocks": [(e.tag + str(sum(1 for _ in e.iterancestors("ul"))), say(e)) for e in article.iter() if e.get("data-size") is not None and e.tag not in ("table", "figure")],
            "cells": collections.Counter(say(c) for c in article.iter("td", "th")),
            "tables": [[[(c.tag, c.get("colspan"), c.get("rowspan"), say(c)) for c in tr if c.tag in ("td", "th")] for tr in t.iter("tr")] for t in tables],
            "shapes": [grid(t) for t in tables]}


def one(job):
    """Runs in its own process: PyMuPDF is not safe to share."""
    row, new, dst, code, nous, nous_status = job
    sys.path.insert(0, str(code))
    import read_pymupdf, checks
    from page_html import page_html
    from run import with_figures
    dst = Path(dst); dst.mkdir(parents=True, exist_ok=True)
    out = {k: row[k] for k in ("document", "page", "rel_path", "status", "reader", "rounds", "language", "seconds", "fail", "note")}
    title = Path(row["rel_path"]).stem
    out.update(title=title, nous_status=nous_status)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            read_pymupdf.split_page(UNITED / row["rel_path"], row["page"], tmp)
            import pymupdf
            with pymupdf.open(tmp / "page.pdf") as d: out["size"], own = [d[0].rect.width, d[0].rect.height], d[0].get_text()
            printed = [checks.second_reading(tmp / "page.pdf"), own]
            shutil.copyfile(tmp / "source.png", dst / "source.png")
            blocks = read_pymupdf.read(tmp / "page.pdf")
            check = checks.check(tmp / "page.pdf", page_html(blocks, title, row["page"]), blocks, checks.second_reading(tmp / "page.pdf"))
            (dst / "before.html").write_text(page_html(with_figures(blocks, tmp / "page.pdf"), title, row["page"], row["language"] or "en"), encoding="utf-8")
    except Exception as e:
        return {**out, "load_error": f"{type(e).__name__}: {e}"[:300]}
    f = {"before": facts(dst / "before.html")}
    new = Path(new)
    for old in ("after.html", "nous.html", "detail.json"): (dst / old).unlink(missing_ok=True)
    if (new / "page.html").exists():
        shutil.copyfile(new / "page.html", dst / "after.html"); f["after"] = facts(dst / "after.html")
        c = json.loads((new / "check.json").read_text())
        h = c["history"]
        (dst / "detail.json").write_text(json.dumps([{k: r.get(k) for k in ("round", "reader", "verdict", "edits", "refused", "left_over")} for r in h], ensure_ascii=False))
        if h and h[0]["reader"] == "pymupdf": out["same_start"] = h[0]["check"] == json.loads(json.dumps(check))
    if nous:
        (dst / "nous.html").write_text(nous, encoding="utf-8"); f["nous"] = facts(dst / "nous.html")
    out["printed"] = {k: not_printed(dst / f"{k}.html", printed) for k in f if k != "before"}
    out["tables"] = {k: v["shapes"] for k, v in f.items()}
    def differ(a, b):
        if a not in f or b not in f: return None
        x, y = f[a], f[b]
        return {"text": collections.Counter(x["blocks"]) != collections.Counter(y["blocks"]) or [t for _, t in x["blocks"]] != [t for _, t in y["blocks"]],
                "cells": x["cells"] != y["cells"], "table": x["tables"] != y["tables"], "shape": x["shapes"] != y["shapes"]}
    out["changed"], out["vs_nous"] = differ("before", "after"), differ("after", "nous")
    return out


def main(name, results):
    if not re.fullmatch(r"[a-z0-9_-]+", name): sys.exit("the set's name may hold only a-z, 0-9, - and _")
    data, t = HERE / "data" / name, time.time()
    data.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ZIP) as z:
        tmp = Path(tmp)
        with tarfile.open(results) as tar: tar.extractall(tmp / "new", filter="data")
        for n in z.namelist():
            if re.fullmatch(r"work/src/\w+\.py", n): z.extract(n, tmp)
        code, have = tmp / "work/src", set(z.namelist())
        reference = json.loads(z.read("work/reference.json"))
        db = sqlite3.connect(tmp / "new/run.db"); db.row_factory = sqlite3.Row
        jobs = []
        for r in map(dict, db.execute("select * from pages order by document, page")):
            r["page"] = int(r["page"])
            if not re.fullmatch(r"[A-Za-z0-9._+-]+", r["document"]) or not re.fullmatch(r"pdfs/[^\0]+", r["rel_path"]) or ".." in r["rel_path"]: continue
            k = f"{r['document']}/page-{r['page']:03d}"
            n = f"work/reference/{k}.html"
            jobs.append((r, str(tmp / "new" / k), str(data / k), str(code), z.read(n).decode() if n in have else None, reference.get(k)))
        with ProcessPoolExecutor(max(2, min(8, (os.cpu_count() or 4) - 2))) as pool: pages = list(pool.map(one, jobs, chunksize=4))
    part = data / "index.json.part"
    part.write_text(json.dumps({"set": name, "loaded": time.strftime("%Y-%m-%d %H:%M"), "pages": pages}, ensure_ascii=False)); os.replace(part, data / "index.json")
    bad = [p for p in pages if p.get("load_error")]
    c = lambda f: sum(bool(f(p)) for p in pages)
    print(f"{name}: {len(pages)} pages in {time.time() - t:.0f} s; {c(lambda p: 'after' in p.get('tables', {}))} with a Colab result, {c(lambda p: 'nous' in p.get('tables', {}))} with a Nous result, {len(bad)} could not be loaded")
    print(f"  changed by the model: {c(lambda p: p.get('changed') and (p['changed']['text'] or p['changed']['table']))}; tables changed: {c(lambda p: p.get('changed') and p['changed']['table'])}")
    print(f"  table cells differ from Nous: {c(lambda p: p.get('vs_nous') and p['vs_nous']['cells'])}; table structure differs: {c(lambda p: p.get('vs_nous') and p['vs_nous']['table'])}")
    print(f"  words or numbers that are not printed in the PDF: {c(lambda p: ((p.get('printed') or {}).get('after') or {}).get('extra'))}; no PDF text to compare with: {c(lambda p: 'after' in (p.get('printed') or {}) and not p['printed']['after'])}")
    s = [p["same_start"] for p in pages if "same_start" in p]
    print(f"  'before' passes the same checks as on Colab, word for word: {sum(s)} of {len(s)}")
    for p in bad: print("  ", p["document"], p["page"], p["load_error"])


if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
