"""Puts two changes of page_html.py into pages that are already finished: no empty first row in tables without column names, and checkbox signs instead of bullets.

    python clean_pages.py          counts
    python clean_pages.py --write  changes the pages; the old ones go to runs/pages_before_cleaning/<same path>
"""
import csv
import html
import re
import sys
import json
from collections import Counter

from config import HOME
from page_html import BOXES

EMPTY = re.compile(r"(<table[^>]*>)<tr>(?:<th(?: colspan=\d+)?></th>)+</tr>(?=<tr>)")
ITEM = re.compile(r'(<li[^>]*><span class="m">)([^<]*)(</span>)(.*?)(?=</li>)', re.S)


def main():
    n, seen, skipped = Counter(), set(), []
    for r in csv.DictReader(open(HOME / "planning/batch2_final.csv", encoding="utf-8-sig")):
        if not r["state"].startswith("finished") or r["folder"] in seen:
            continue
        seen.add(r["folder"])
        f, who = HOME / r["folder"] / "page.html", "Opus" if "out_opus" in r["folder"] else "code"
        old = f.read_text(encoding="utf-8")
        new, rows = EMPTY.subn(r"\1", old) if who == "Opus" else (old, 0)
        items = [b for b in json.loads((HOME / r["folder"] / "blocks.json").read_text()) if b["type"] == "item"]
        boxes = sum((b.get("marker") or "") in BOXES for b in items)
        if boxes:
            if [html.unescape(m[4]) for m in ITEM.finditer(new)] != [b.get("text") or "" for b in items]:
                skipped.append(r["folder"])
                boxes = 0
            else:
                k = iter(items)
                new = ITEM.sub(lambda m: m[1] + BOXES.get(next(k).get("marker") or "", m[2]) + m[3] + m[4], new)
        if new == old:
            continue
        n[who, "empty first rows"] += rows
        n[who, "pages with one"] += rows > 0
        n[who, "box signs"] += boxes
        n[who, "pages with box signs"] += boxes > 0
        n[who, "pages changed"] += 1
        if "--write" in sys.argv:
            keep = HOME / "runs/pages_before_cleaning" / r["folder"] / "page.html"
            if not keep.exists():
                keep.parent.mkdir(parents=True, exist_ok=True)
                keep.write_text(old, encoding="utf-8")
            f.write_text(new, encoding="utf-8")
    print(*sorted(n.items()), sep="\n")
    print("not changed, list differs from the data:", len(skipped), skipped[:8])


if __name__ == "__main__":
    main()
