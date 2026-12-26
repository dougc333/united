"""The New Jersey dentist lists and the Texas pharmacy list: read each printed column from top to bottom. No AI.

The general reader mixed the columns on many of these pages, so that a name stood apart from its address. checks.py can't see that: it compares
words, not their order. These lists have fixed columns, so the edges below were measured. Old files: runs/pages_before_lists/<same path>

    python fix_lists.py [--write]
"""
import csv
import html
import json
import re
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf

import checks
import read_pymupdf
from config import HOME, PDFS
from page_html import page_html
from run import with_figures


def layout(name, page, words):
    """(left edges of the second and third column, top and bottom of the columns), or None for a page that is no list."""
    text = " ".join(w[4] for w in words)
    index, phones = text.count("....") > 5, len(re.findall(r"\(\d{3}\) \d{3}-\d{4}", text))
    if not index and not phones:
        return None
    rules = sorted(y for y, a, b in read_pymupdf.level_lines(page) if b - a > 400)
    if "Table of Contents" in text:
        return [], 0, rules[-1] if len(rules) > 1 else 717
    if "-smiles" in name:
        return ([222, 420], 45, 740) if phones > 1 and not rules else None
    if name.startswith("TX-"):
        return ([222, 403], rules[0], rules[1]) if len(rules) == 2 else None
    if index:
        return [315], rules[0] if len(rules) > 1 else 0, rules[-1] if rules else 717
    return ([315], rules[0], rules[1]) if len(rules) == 2 else None


def lines_of(words):
    rows = []
    for w in sorted(words, key=lambda w: w[1] + w[3]):
        y = (w[1] + w[3]) / 2
        if rows and y - rows[-1][0] < 4.5:
            rows[-1][1].append(w)
        else:
            rows.append((y, [w]))
    return [sorted(r) for _, r in rows]


def block(kind, ws, n=1):
    size = Counter(round(w[8], 1) for w in ws).most_common(1)[0][0]
    text = re.sub(r"\.{4,}", " ...", " ".join(w[4] for w in ws))
    return {"type": kind, "text": re.sub(r" +", " ", text), "box": [round(min(w[0] for w in ws), 1), round(min(w[1] for w in ws), 1), round(max(w[2] for w in ws), 1), round(max(w[3] for w in ws), 1)],
            "size": size, "bold": all(w[7] for w in ws), "lines": n}


def read(name, page):
    words = [w for w in read_pymupdf.words_on(page)[0]]
    lay = layout(name, page, words)
    if not lay:
        return None
    edges, top, bottom = lay
    mid = lambda w: (w[1] + w[3]) / 2  # noqa: E731
    body = [w for w in words if top < mid(w) < bottom]
    if any(w[0] < e - 1 and w[2] > e + 12 for w in body for e in edges):
        return "a word crosses the edge of a column"
    out = []
    for r in lines_of([w for w in words if mid(w) <= top]):
        parts = [[r[0]]]
        for w in r[1:]:
            parts.append([w]) if w[0] - parts[-1][-1][2] > 60 else parts[-1].append(w)
        out += [block("footer" if re.fullmatch(r"(Page )?\d+", " ".join(w[4] for w in p)) else "heading", p) for p in parts]
    for a, b in zip([0, *edges], [*edges, 9999]):
        ws = [w for w in body if a <= w[0] < b]
        left, prev = min((w[0] for w in ws), default=0), None
        for r in lines_of(ws):
            bold = r[0][7] and re.search(r"[^\W_]", r[0][4]) or r[0][4] == "-" and r[0][7]
            if prev and (r[0][0] > left + 60 or not bold and not prev[0] and prev[1][-1][4][-1] in ",;" or bold and prev[0] and r[0][1] - prev[1][-1][3] < 6):
                prev[1].extend(r)
                prev[2] += 1
                continue
            prev = [bool(bold), list(r), 1]
            out.append(prev)
    out = [b if isinstance(b, dict) else block("heading" if b[0] else "paragraph", b[1], b[2]) for b in out]
    foot = lines_of([w for w in words if mid(w) >= bottom])
    if name.startswith("TX-") and foot and bottom < 650:
        out.append(block("paragraph", [w for r in foot for w in r], len(foot)))
    else:
        out += [block("footer", r) for r in foot]
    return [b for b in out if b["type"] != "footer"] + [b for b in out if b["type"] == "footer"]


def job(a):
    rel, rows = a
    found = []
    with tempfile.TemporaryDirectory() as t:
        for r in rows:
            f, into, n = Path(t) / "p.pdf", HOME / r["folder"], int(r["page"])
            with pymupdf.open(PDFS.parent / rel) as one:
                one.select([n - 1])
                one.save(f, garbage=2)
            with pymupdf.open(f) as doc:
                blocks = read(Path(rel).name, doc[0])
            if not isinstance(blocks, list):
                found.append((r["document"], n, blocks or "no list", ""))
                continue
            old = (into / "page.html").read_text(encoding="utf-8")
            title, lang = html.unescape(re.search(r"<title>(.*) page \d+</title>", old)[1]), re.search(r'<html lang="([^"]*)', old)[1]
            blocks = with_figures(read_pymupdf.number(blocks), f)
            new = page_html(blocks, title, n, lang)
            result = checks.check(f, new, blocks)
            if result["fail"]:
                found.append((r["document"], n, "fails the check", str(result["fail"])[:150]))
                continue
            found.append((r["document"], n, "read again" if new != old else "same", ""))
            if "--write" in sys.argv and new != old:
                keep = HOME / "runs/pages_before_lists" / r["folder"]
                if not keep.exists():
                    shutil.copytree(into, keep)
                (into / "blocks.json").write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
                (into / "page.html").write_text(new, encoding="utf-8")
                (into / "check.json").write_text(json.dumps({"status": "passed by code", "why": [], **result}, ensure_ascii=False), encoding="utf-8")
    return found


if __name__ == "__main__":
    groups = defaultdict(list)
    for r in csv.DictReader(open(HOME / "planning/batch2_final.csv", encoding="utf-8-sig")):
        if r["read_by"] == "code" and r["state"].startswith("finished") and re.match(r"NJ-(Smiles|Mobile|Dental-(Age|IDD)|[a-z]+-smiles)|TX-Medici?ai?d-Pharmacy", r["document"]):
            groups[r["rel_path"]].append(r)
    with ProcessPoolExecutor(5) as pool:
        found = [x for l in pool.map(job, groups.items()) for x in l]
    c = defaultdict(list)
    for d, n, what, why in found:
        c[what].append((d[:44], n, why))
    for k, v in c.items():
        print(len(v), k, v[:12] if k != "read again" else "")
    json.dump(found, open(HOME / "planning/fix_lists.json", "w"))
