"""Two forms that passed the free checks but were wrong, seen by eye. No AI. Old files: runs/pages_before_order/<same path>

    the enrollment kits' "Additional Benefit Verification Form": the right column of the conditions stood after the physician's section
    Travel Medical claim form, page 3: "No" stood in the column "If so, from whom?"
"""
import csv
import html
import json
import re
from collections import Counter

from config import HOME
from page_html import page_html


def kit(blocks):
    y = {k: next(b["box"][1] for b in blocks if b["text"].startswith(k)) for k in ("Please select", "Treating physician")}
    body, feet = [b for b in blocks if b["type"] != "footer"], [b for b in blocks if b["type"] == "footer"]
    top = sorted((b for b in body if b["box"][1] <= y["Please select"] + 1), key=lambda b: b["box"][1])
    end = sorted((b for b in body if b["box"][1] >= y["Treating physician"] - 1), key=lambda b: (round(b["box"][1] / 6), b["box"][0]))
    mid = sorted((b for b in body if b not in top and b not in end), key=lambda b: (b["box"][0] > 200, b["box"][1]))
    return top + mid + end + feet


def travel(blocks):
    for b in blocks:
        for r in b.get("rows") or []:
            if len(r) == 5 and r[2] == "☐ Yes" and r[3] == "☐ No":
                r[2], r[3] = "☐ Yes ☐ No", ""
    return blocks


def main():
    n = Counter()
    for r in csv.DictReader(open(HOME / "planning/batch2_final.csv", encoding="utf-8-sig")):
        f = HOME / r["folder"]
        if r["read_by"] != "code" or not r["state"].startswith("finished") or not ("enrollmentkit" in r["rel_path"] or "TM-Travel-Medical" in r["rel_path"]):
            continue
        blocks = json.loads((f / "blocks.json").read_text())
        words = " ".join(b["text"] for b in blocks)
        rule = kit if "Qualifying clinical conditions" in words and "Treating physician information" in words and "HIV/AIDS" in words else travel if "TM-Travel" in r["rel_path"] else None
        if not rule:
            continue
        old = (f / "page.html").read_text(encoding="utf-8")
        title, lang = html.unescape(re.search(r"<title>(.*) page \d+</title>", old)[1]), re.search(r'<html lang="([^"]*)', old)[1]
        if page_html(blocks, title, int(r["page"]), lang) != old:
            n["left alone"] += 1
            continue
        before, new = json.dumps(blocks), rule(json.loads(json.dumps(blocks)))
        if json.dumps(new) == before:
            continue
        keep = HOME / "runs/pages_before_order" / r["folder"]
        keep.mkdir(parents=True, exist_ok=True)
        (keep / "blocks.json").write_bytes((f / "blocks.json").read_bytes())
        (keep / "page.html").write_text(old, encoding="utf-8")
        (f / "blocks.json").write_text(json.dumps(new, ensure_ascii=False))
        (f / "page.html").write_text(page_html(new, title, int(r["page"]), lang), encoding="utf-8")
        n[rule.__name__] += 1
        n[rule.__name__, "order " + str(hash(tuple(re.sub(r"\W+", "", b["text"])[:12] for b in new if b["type"] != "footer")) % 1000)] += 1
    print(n)


if __name__ == "__main__":
    main()
