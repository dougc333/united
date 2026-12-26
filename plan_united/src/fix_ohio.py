"""The Ohio list of flu pharmacies (37 pages) is one table printed without lines; the general reader gave its cells as loose lines. No AI.

Old files: runs/pages_before_lists/<same path>.    python fix_ohio.py [--write]
"""
import csv
import html
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

import pymupdf

import checks
import read_pymupdf
from config import HOME, PDFS
from fix_lists import lines_of
from page_html import page_html

HEAD = ["Name", "Address", "City", "State", "Zip Code", "Phone"]

if __name__ == "__main__":
    total = 0
    for r in csv.DictReader(open(HOME / "planning/batch2_final.csv", encoding="utf-8-sig")):
        if not r["document"].startswith("Ohio-list-of-flu"):
            continue
        into, n = HOME / r["folder"], int(r["page"])
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "p.pdf"
            with pymupdf.open(PDFS.parent / r["rel_path"]) as one:
                one.select([n - 1])
                one[0].remove_rotation()
                one.save(f, garbage=2)
            with pymupdf.open(f) as doc:
                words = read_pymupdf.words_on(doc[0])[0]
            rows = lines_of(words)
            at = next(i for i, x in enumerate(rows) if [w[4] for w in x][:3] == ["Name", "Address", "City"])
            head = rows[at]
            left = {w[4]: w[0] for w in head}
            edges = [left["Address"] - 3, left["City"] - 3, left["State"] - 3, left["State"] + 26, left["Phone"] - 3]
            table, after = [HEAD], []
            for x in rows[at + 1:]:
                cells = [" ".join(w[4] for w in x if sum((w[0] + (w[2] if 3 <= sum(w[0] >= e for e in edges) <= 4 else w[0])) / 2 >= e for e in edges) == k) for k in range(6)]
                (table if re.fullmatch(r"\(\d{3}\) ?\d{3}[-\u2010]\d{4}", cells[5]) and re.fullmatch(r"\d{5}(-?\d{4})?", cells[4]) and cells[3] == "OH" else after).append(cells if cells[3] == "OH" else x)
        body = [w for x in rows[at:at + len(table)] for w in x]
        box = [round(min(w[0] for w in body), 1), round(min(w[1] for w in body), 1), round(max(w[2] for w in body), 1), round(max(w[3] for w in body), 1)]
        blocks = [{"type": "paragraph", "text": " ".join(w[4] for w in x), "box": [round(v, 1) for v in x[0][:4]], "size": round(x[0][8], 1), "bold": False, "lines": 1} for x in rows[:at]]
        blocks.append({"type": "table", "text": "", "size": 10, "rows": table, "box": box, "verdict": "correct", "why": [], "cells": 6 * len(table), "from": "fix_ohio"})
        odd = [x for x in after if isinstance(x[0], str) or not re.match(r"Page \d+ of \d+", " ".join(w[4] for w in x))]
        blocks += [{"type": "footer", "text": " ".join(w[4] for w in x), "box": [round(v, 1) for v in x[0][:4]], "size": 10, "bold": False, "lines": 1} for x in after if x not in odd]
        old = (into / "page.html").read_text(encoding="utf-8")
        title, lang = html.unescape(re.search(r"<title>(.*) page \d+</title>", old)[1]), re.search(r'<html lang="([^"]*)', old)[1]
        new = page_html(read_pymupdf.number(blocks), title, n, lang)
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "p.pdf"
            with pymupdf.open(PDFS.parent / r["rel_path"]) as one:
                one.select([n - 1])
                one[0].remove_rotation()
                one.save(f, garbage=2)
            result = checks.check(f, new, blocks)
        empty = [x for x in table if not all(x)]
        total += len(table) - 1
        if odd or empty or result["fail"]:
            print(n, "NOT REPAIRED", odd[:2], empty[:2], result["fail"])
            continue
        if "--write" in sys.argv:
            keep = HOME / "runs/pages_before_lists" / r["folder"]
            if not keep.exists():
                shutil.copytree(into, keep)
            (into / "blocks.json").write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
            (into / "page.html").write_text(new, encoding="utf-8")
            (into / "check.json").write_text(json.dumps({"status": "passed by code", "why": [], **result}, ensure_ascii=False), encoding="utf-8")
    print(total, "pharmacies")
