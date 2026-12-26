"""Step 1: which layout is each document in? Decided from up to 12 of its pages, by code."""
from __future__ import annotations

import random
import re
from collections import Counter

import pymupdf

import reader
from records import PHONE

ANY_PHONE = re.compile(PHONE.pattern + r"|(?<!\d)[2-9]\d{9}(?!\d)")


def one(path: str, pages: list[int], seed: int = 20261225) -> dict:
    pick = sorted(random.Random(seed).sample(pages, min(12, len(pages))))
    votes, grid, phones, zips, tried = Counter(), 0, 0, 0, 0
    with pymupdf.open(path) as doc:
        for n in pick:
            p = reader.read(doc, n)
            text = doc[n - 1].get_text()
            found = len(ANY_PHONE.findall(text))
            phones += found
            here = len(re.findall(r"\b[A-Z]{2},?\s+\d{5}\b", text))
            zips += here
            if p.layout and (found >= 3 and here >= 3 or p.kind == "index" or re.search(r"NPI|Provider ID|Provider #|Group Name:|Ages:|State License|Languages Spoken", text)):
                votes[p.layout] += 1
            elif found >= 3 and tried < 5:
                tried += 1
                grid += any(t.row_count >= 3 and t.col_count >= 3 for t in doc[n - 1].find_tables().tables)
        size = [round(doc[0].rect.width), round(doc[0].rect.height)]
    if votes and votes.most_common(1)[0][1] >= .2 * len(pick):
        layout = votes.most_common(1)[0][0]
    elif grid and grid >= .5 * tried:
        layout = "table"
    elif phones >= 1.5 * len(pick) and zips >= 1.5 * len(pick):
        layout = "other list"
    else:
        layout = "no list"
    return {"path": path, "pages": len(pages), "layout": layout, "looked_at": len(pick), "size": size, "phones": phones}
