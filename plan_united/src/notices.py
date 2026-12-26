"""Hard pages of English documents that only say "free language help" in many languages. The person agreed to leave these out everywhere (2026-12-25).
Adds them to planning/leave_out_agreed.json as kind "language notice (hard page)"; remove those entries to undo. No AI."""
import csv
import json
import re
import sqlite3
import sys
from collections import Counter

import pymupdf

from config import AGREED, HOME, PDFS

NAMES = "Arabic|Amharic|Armenian|Bengali|Burmese|Cambodian|Khmer|Mon-Khmer|Chinese|Traditional Chinese|Simplified Chinese|Farsi|Persian|French|French Creole|Haitian Creole|German|Greek|Gujarati|Hebrew|Hindi|Hmong|Ilocano|Italian|Japanese|Korean|Lao|Laotian|Marathi|Marshallese|Navajo|Nepali|Norwegian|Oromo|Pashto|Pennsylvania Dutch|Pohnpeian|Polish|Portuguese|Punjabi|Romanian|Russian|Samoan|Serbo-Croatian|Somali|Spanish|Swahili|Syriac|Tagalog|Telugu|Thai|Tongan|Ukrainian|Urdu|Vietnamese|Yoruba|Yiddish"
EN = set("the and of to for you your in is are or with not may this that by on if be as from will have can at we our any".split())


def is_notice(text):
    names = set(re.findall(rf"({NAMES})\)", text))
    letters = [c for c in text if c.isalpha()]
    foreign = sum(ord(c) > 0x370 for c in letters) / max(1, len(letters))
    ws = re.findall(r"[^\W\d_]+", text.casefold())
    english = sum(w in EN for w in ws) / max(1, len(ws))
    return len(names) >= 2 and (foreign > 0.2 or english < 0.12 and len(ws) > 30), len(names), round(foreign, 2), round(english, 2)


if __name__ == "__main__":
    ids = {(r, p): d for d, p, r in sqlite3.connect(f"file:{HOME / 'out_batch2/run.db'}?mode=ro", uri=True).execute("select document,page,rel_path from pages")}
    agreed = json.loads(AGREED.read_text())
    have = {(a["rel_path"], a["page"]) for a in agreed}
    new = []
    for r in csv.DictReader(open(HOME / "planning/hard_pages.csv", encoding="utf-8-sig")):
        k = r["rel_path"], int(r["page"])
        if k in have:
            continue
        with pymupdf.open(PDFS.parent / k[0]) as d:
            yes, *how = is_notice(d[k[1] - 1].get_text())
        if yes:
            new.append({"rel_path": k[0], "document": ids[k], "page": k[1], "kind": "language notice (hard page)"})
            print(how, k[0][-50:], k[1])
    print(len(new), "pages")
    if "--save" in sys.argv:
        AGREED.write_text(json.dumps(agreed + new, ensure_ascii=False, indent=0))
