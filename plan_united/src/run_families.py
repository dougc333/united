"""Reads the pages of the designs in families.py again, with the design's rule. No model.

    python run_families.py dental            try: count, write nothing
    python run_families.py dental --save     write the pages that pass; the page before is kept in <page>/before-rule/
    python run_families.py dental --undo     put the old pages back
    python run_families.py repair [--only REGEX] [--save]   the general repairs of repair_tables.py, on hard pages only

A page is written only if the rule was used and the page then passes every free check. All else stays as it was.
planning/fixed_by_code.csv lists the hard pages that pass now. The list of hard pages itself is not changed.
"""
import csv
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf

import families
from config import HOME, PDFS
from page_html import page_html
from run import with_figures
from run_tables import OUT, one_page

FILES = ("blocks.json", "page.html", "check.json")
DONE = HOME / "planning/fixed_by_code.csv"
PARTLY = {"annual": ["two line charts are not read"]}  # the table is written, but the page still needs a model
PART = HOME / "planning/tables_fixed_by_code.csv"


def again(job):
    rel, page, document, status, save, name = job
    f = Path(tempfile.gettempdir()) / f"family_{os.getpid()}.pdf"
    with pymupdf.open(PDFS.parent / rel) as one:
        one.select([page - 1])
        if one[0].rotation:
            one[0].remove_rotation()
        one.save(f, garbage=2)
    try:
        blocks, result, new, why = one_page(f, rel, page, Path(rel).stem)
    except Exception as e:  # noqa: BLE001
        return rel, page, document, status, "error", f"{type(e).__name__}: {e}", 0, 0
    used = [b for b in blocks if str(b.get("from", "")).startswith("repair: " if name == "repair" else f"rule: {name}")]
    if not used:
        return rel, page, document, status, "no rule", "", 0, 0
    if sum(b["type"] != "table" and bool(re.fullmatch(r"\W*(yes|no)\W*", str(b.get("text", "")), re.I)) for b in blocks) > 1:
        new, why = "for the model", ["the end of the table was left outside it"]
    if save and (new == "passed by code" or name in PARTLY and why == PARTLY[name]):
        into = OUT / document / f"page-{page:03d}"
        old = into / "before-rule"
        if not old.exists():
            old.mkdir()
            for x in FILES:
                shutil.copyfile(into / x, old / x)
            (old / "status.txt").write_text(status)
        blocks = with_figures(blocks, f)
        (into / "blocks.json").write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
        (into / "page.html").write_text(page_html(blocks, Path(rel).stem, page), encoding="utf-8")
        (into / "check.json").write_text(json.dumps({"status": new, "why": why, "rule": name, **result}, ensure_ascii=False), encoding="utf-8")
    tables = [b for b in blocks if b["type"] == "table"]
    return rel, page, document, status, new, "; ".join(why)[:300], len(tables), result["words"]


def main(name, save, undo):
    rx = re.compile(".") if name == "repair" else families.RULES[name][0]
    db = sqlite3.connect(OUT / "run.db")
    pages = [r for r in db.execute("select rel_path,page,document,status,why from pages") if rx.search(r[0])]
    if name == "repair" and not undo:  # only hard pages, so that nothing that was right can change
        hard = {(r["rel_path"], int(r["page"])) for r in csv.DictReader(open(HOME / "planning/hard_causes.csv", encoding="utf-8-sig"))}
        only = re.compile(sys.argv[sys.argv.index("--only") + 1]) if "--only" in sys.argv else rx
        pages = [p for p in pages if (p[0], p[1]) in hard and p[3] == "for the model" and only.search(p[0])]
    if name != "repair" and not undo:  # hard pages, and pages this rule has fixed before; never a page that passed without it
        listed = {(r["document"], int(r["page"])) for r in csv.DictReader(open(DONE))} if DONE.exists() else set()
        pages = [p for p in pages if p[3] == "for the model" or (p[2], p[1]) in listed]
    if undo:
        n, back = 0, set()
        if "--only" in sys.argv:
            pages = [p for p in pages if re.search(sys.argv[sys.argv.index("--only") + 1], p[0])]
        for rel, page, document, _, _ in pages:
            old = OUT / document / f"page-{page:03d}/before-rule"
            if old.exists() and json.loads((old.parent / "check.json").read_text()).get("rule") == name:
                for x in FILES:
                    shutil.copyfile(old / x, old.parent / x)
                why = "; ".join(json.loads((old / "check.json").read_text()).get("why", []))[:400]
                db.execute("update pages set status=?, why=? where document=? and page=?", ((old / "status.txt").read_text(), why, document, page))
                shutil.rmtree(old)
                n += 1
                back.add((document, page))
        db.commit()
        rows = [r for r in csv.DictReader(open(DONE))] if DONE.exists() else []
        write([r for r in rows if r["rule"] != name or (r["document"], int(r["page"])) not in back])
        return print("put back", n)
    with ProcessPoolExecutor(4) as pool:
        got = list(pool.map(again, [(*p[:4], save, name) for p in pages], chunksize=8))
    count = {}
    for g in got:
        count[g[3], g[4]] = count.get((g[3], g[4]), 0) + 1
    print(name, len(pages), "pages (before, now):", count)
    for g in [g for g in got if g[4] == "for the model" or g[4] == "error"][:12]:
        print("  still hard:", g[2], g[1], g[3], "|", g[5][:200])
    if save:
        for g in got:
            if g[4] == "passed by code":
                db.execute("update pages set status=?, why='', tables=?, tables_right=? where document=? and page=?", (g[4], g[6], g[6], g[2], g[1]))
            elif name in PARTLY and g[5] == PARTLY[name][0]:
                db.execute("update pages set why=?, tables=?, tables_right=? where document=? and page=?", (g[5], g[6], g[6], g[2], g[1]))
        db.commit()
        if name in PARTLY:
            write([{"rel_path": g[0], "page": g[1], "document": g[2], "rule": name} for g in got if g[5] == PARTLY[name][0]], PART)
        rows = [r for r in csv.DictReader(open(DONE))] if DONE.exists() else []
        new = [{"rel_path": g[0], "page": g[1], "document": g[2], "rule": name} for g in got if g[3] == "for the model" and g[4] == "passed by code"]
        write([r for r in rows if r["rule"] != name or not any((r["document"], int(r["page"])) == (x["document"], x["page"]) for x in new)] + new)
        print("newly passed and listed:", len(new))


def write(rows, path=DONE):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, ["rel_path", "page", "document", "rule"])
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1], "--save" in sys.argv, "--undo" in sys.argv)
