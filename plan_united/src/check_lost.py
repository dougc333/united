"""Free check with no filter of my own: which finished pages hold clearly fewer words than their PDF?

checks.py leaves out hidden text by the same rule as the reader, so it can't see a mistake in that rule. This compares with all words the PDF stores.

    python check_lost.py        -> planning/lost_words.csv
"""
import collections
import csv
import html
import json
import re
from concurrent.futures import ProcessPoolExecutor

import pymupdf

from config import HOME


def bag(text):
    return collections.Counter(re.findall(r"\w{2,}", text.lower()))


def job(a):
    rel, rows = a
    out = []
    with pymupdf.open(HOME.parent / "united" / rel if (HOME.parent / "united" / rel).exists() else HOME.parent / rel) as d:
        for r in rows:
            t = (HOME / r["folder"] / "page.html").read_text(encoding="utf-8")
            t = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<style.*?</style>", "", t)))
            have, want = bag(re.sub(r"\W+", " ", t)), bag(re.sub(r"\W+", " ", d[int(r["page"]) - 1].get_text()))
            lost = want - have
            n, m = sum(lost.values()), sum(want.values())
            if n > 8 and n > 0.15 * m:
                out.append({**{k: r[k] for k in ("rel_path", "page", "document", "read_by", "folder")}, "words_in_pdf": m, "lost": n, "some": " ".join(list(lost)[:12])})
    return out


if __name__ == "__main__":
    groups = collections.defaultdict(list)
    for r in csv.DictReader(open(HOME / "planning/batch2_final.csv", encoding="utf-8-sig")):
        if r["state"].startswith("finished") and not r["copy"]:
            groups[r["rel_path"]].append(r)
    with ProcessPoolExecutor(5) as pool:
        found = [x for l in pool.map(job, groups.items(), chunksize=8) for x in l]
    with open(HOME / "planning/lost_words.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, ["rel_path", "page", "document", "read_by", "folder", "words_in_pdf", "lost", "some"])
        w.writeheader()
        w.writerows(found)
    print(sum(map(len, groups.values())), "pages,", len(found), "with lost words", collections.Counter(x["read_by"] for x in found))
    for x in sorted(found, key=lambda x: -x["lost"])[:70]:
        print(x["document"][:48], x["page"], x["read_by"], f'{x["lost"]}/{x["words_in_pdf"]}', x["some"][:90], sep=" | ")
