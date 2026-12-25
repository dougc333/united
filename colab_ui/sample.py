"""Draw the pages for the Opus profile, before Opus reads any of them. Uses no model.

    /Users/dc/geha/.venv/bin/python sample.py [--out DIR]

1. Hard pages: batch 2 pages with the status "for the model", without the pages left out. Drawn at random within page types, at most one page
   of a document. A near copy of a page drawn before is not read again; the first one counts for it. Saved as the set "hard" (data/hard/, with our code's own version as the first draft) and in claude/hard/pages.json.
2. Typical pages: the test pages that were not left out. The 32 with serious Colab errors are done already; all pages with only small Colab
   errors are added to claude/test/pages.json, and 13 pages without any, drawn at random. Results are weighted back to all test pages.
"""
import argparse, collections, json, random, re, shutil, sqlite3
from pathlib import Path
import pymupdf

HERE, PLAN = Path(__file__).resolve().parent, Path("/Users/dc/plan_united")  # PLAN is only read
WANT = {"table with lines, English": 14, "table with lines, Spanish": 8, "table without lines, English": 20, "table without lines, Spanish": 18, "garbled text, English": 14,
        "garbled text, Spanish": 14, "picture": 10, "text": 8, "other language or no clear one": 6}
ES, EN = set("de la el los las para que con una del por su se".split()), set("the and of to for your is are with or in you be".split())


def kind(why, grids, tables, page_html):
    words = re.sub(r"<[^>]+>", " ", page_html.split("<article")[-1]).lower().split()
    es, en = sum(w in ES for w in words), sum(w in EN for w in words)
    if re.search(r"scan|no text", why): return "picture"
    lang = "Spanish" if es > en * 1.2 and es > 5 else "English" if en > 5 else ""
    if re.search("garbled|two scripts|broken into letters", why): k = "garbled text"
    elif "table" in why or tables: k = "table with lines" if grids else "table without lines"
    else: return "text" if lang else "other language or no clear one"
    return f"{k}, {lang}" if lang else "other language or no clear one"


def same(rel, page):
    """Equal for near copies: the page's words and amounts, without document codes, page and phone numbers."""
    with pymupdf.open(HERE.parent / rel) as d:
        t = d[page - 1].get_text().split(); picture = d[page - 1].get_pixmap(dpi=9, colorspace=pymupdf.csGRAY).samples if len(t) < 25 else b""
    return " ".join(sorted(w for w in t if not re.fullmatch(r"[(]?[A-Z]*\d[\w()./_-]*\d{3,}[\w().,/_-]*|\d{1,3}|[YHR]\d{4}\S*", w))), picture


def main():
    a = argparse.ArgumentParser(); a.add_argument("--out", type=Path, default=HERE); o = a.parse_args(); rng = random.Random(20261225)
    db, scan = (sqlite3.connect(f"file:{PLAN / f}?mode=ro", uri=True) for f in ("out_batch2/run.db", "planning/scan.db"))
    out = {(x["document"], x["page"]) for x in json.loads((PLAN / "planning/leave_out_agreed.json").read_text())}
    grids = {(r, p): g for r, p, g in scan.execute("select rel_path, page_num, grids from pages")}
    groups = collections.defaultdict(list)
    for doc, page, rel, why, tables in db.execute("select document, page, rel_path, why, tables from pages where status = 'for the model' order by document, page"):
        f = PLAN / "out_batch2" / doc / f"page-{page:03d}" / "page.html"
        if (doc, page) not in out and f.exists(): groups[kind(why, grids.get((rel, page)) or 0, tables, f.read_text(encoding="utf-8"))].append((doc, page, rel, why, f))
    plan, pages, used, seen, sizes = {}, [], set(), {}, {k: len(v) for k, v in groups.items()}
    for k, n in WANT.items():
        rng.shuffle(groups[k])
        for doc, page, rel, why, f in groups[k]:
            if n == 0: break
            if doc in used: continue
            used.add(doc); sig = same(rel, page)
            if sig in seen: plan[seen[sig]]["stands_for"] += 1; continue  # a near copy of a page drawn before: that result counts once more
            n -= 1; seen[sig] = key = f"{doc}/page-{page:03d}"; d = o.out / "data/hard" / key; d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, d / "before.html"); (d / "detail.json").write_text("[]")
            with pymupdf.open(HERE.parent / rel) as pdf:
                p = pdf[page - 1]
                if p.rotation: p.remove_rotation()
                p.get_pixmap(dpi=110).save(d / "source.png"); size = [p.rect.width, p.rect.height]
            plan[key] = {"group": k, "colab": 0, "stands_for": 1}
            pages.append({"document": doc, "page": page, "rel_path": rel, "title": Path(rel).stem, "status": "for the model", "fail": why[:200], "size": size, "tables": {"before": []}, "language": ""})
    (o.out / "claude/hard").mkdir(parents=True, exist_ok=True)
    (o.out / "data/hard/index.json").write_text(json.dumps({"set": "hard", "pages": pages}, ensure_ascii=False, indent=1))
    (o.out / "claude/hard/pages.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    (o.out / "claude/hard/sizes.json").write_text(json.dumps(sizes, indent=1))
    old, test = json.loads((HERE / "claude/test/pages.json").read_text()), json.loads((HERE / "data/test/index.json").read_text())["pages"]
    reviews = json.loads((HERE / "reviews/test.json").read_text()); whole = {k.split("/")[0] for k, v in reviews.items() if v.get("leave_out") == "document"}
    live = [k for p in test if p["document"] not in whole and not reviews.get(k := f"{p['document']}/page-{p['page']:03d}", {}).get("leave_out")]
    marks = json.loads((HERE / "judge/test.json").read_text()); slips = lambda k: any(i["check"] != "false" for i in marks.get(k, {}).get("issues", []))
    for k, v in old.items():
        if v["group"] == "colab right": v["group"] = "colab small" if slips(k) else "colab clean"  # 13 clean pages were drawn at random with the first 20
    more = [k for k in live if k not in old and slips(k)]; random.Random(20261225).shuffle(more)
    old.update({k: {"group": "colab small", "colab": 0} for k in more})
    (o.out / "claude/test").mkdir(parents=True, exist_ok=True); (o.out / "claude/test/pages.json").write_text(json.dumps(old, indent=1))
    print("hard pages in all", sum(sizes.values()), "drawn", len(plan))
    for k in WANT: print(f"  {k}: {sum(v['group'] == k for v in plan.values())} of {sizes.get(k, 0)}")
    print("typical:", collections.Counter(v["group"] for v in old.values()), "clean pages in all:", sum(not slips(k) for k in live))


if __name__ == "__main__": main()
