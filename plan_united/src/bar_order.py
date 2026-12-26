"""Text that stands above a full-width colored bar but comes after the bar's words in the finished page: the reading order is wrong. No AI.

    python bar_order.py        planning/bar_order.csv
"""
import csv
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import pymupdf

from config import HOME, PDFS


def look(job):
    rel, pages = job
    out = []
    with pymupdf.open(PDFS.parent / rel) as doc:
        for p, folder in pages:
            blocks = [b for b in json.loads((HOME / folder / "blocks.json").read_text()) if b.get("box") and b["type"] not in ("footer", "watermark", "figure")]
            if len(blocks) < 3 or doc[p - 1].rotation:
                continue
            x0, x1 = min(b["box"][0] for b in blocks), max(b["box"][2] for b in blocks)
            bars = [g["rect"] for g in doc[p - 1].get_drawings() if g["fill"] is not None and min(g["fill"]) < 0.96 and 10 < g["rect"].height < 45 and g["rect"].x0 < x0 + 12 and g["rect"].x1 > x1 - 12]
            worst = 0
            for r in bars:
                k = next((k for k, b in enumerate(blocks) if b["type"] != "table" and b["box"][1] >= r.y0 - 3 and b["box"][3] <= r.y1 + 3), None)
                if k is not None:
                    worst = max(worst, sum(b["box"][3] <= r.y0 + 2 for b in blocks[k + 1:]))
            if worst:
                out.append((rel, p, folder, worst))
    return out


if __name__ == "__main__":
    jobs = defaultdict(list)
    for r in csv.DictReader(open(HOME / "planning/batch2_final.csv", encoding="utf-8-sig")):
        if r["read_by"] in ("code", "Opus") and r["state"].startswith("finished"):
            jobs[r["rel_path"]].append((int(r["page"]), r["folder"]))
    with ProcessPoolExecutor(4) as x:
        found = [o for part in x.map(look, jobs.items()) for o in part]
    with open(HOME / "planning/bar_order.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["rel_path", "page", "folder", "blocks_after_the_bar"])
        w.writerows(found)
    print(len(found), Counter((o[2].split("/")[0]) for o in found))
    print(Counter(o[2].split("/")[1][:28] for o in found).most_common(40))
