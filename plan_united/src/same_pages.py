"""Which pages waiting for the LLM are copies of each other, so that one reading can serve several. No AI.

    python same_pages.py            -> planning/same_pages.csv and a count

same      picture and words are identical: one reading serves all
parts     identical except for some words whose text can be trusted: one reading serves all, and code puts in the differing words
different needs its own reading
A page is only compared with the first page of a group; anything unsure counts as different.
"""
import csv
import hashlib
import sqlite3
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
import pymupdf

from config import HOME, PDFS, left_out

DB = HOME / "out_batch2/run.db"
K = 100 / 72


def look(job):
    """Key and evidence of the waiting pages of one document."""
    rel, pages = job
    out = []
    with pymupdf.open(PDFS.parent / rel) as doc:
        for p, why in pages:
            page = doc[p - 1]
            x = page.get_pixmap(dpi=100, colorspace=pymupdf.csGRAY, alpha=False)
            img = np.frombuffer(x.samples, np.uint8).reshape(x.height, x.stride)[:, :x.width]
            m = page.rotation_matrix
            words = [(tuple(round(v, 1) for v in pymupdf.Rect(w[:4]) * m), w[4]) for w in page.get_text("words", sort=True)]
            same = hashlib.sha256(img.tobytes() + repr([w[1] for w in words]).encode() + repr(img.shape).encode()).hexdigest()
            out.append((rel, p, why, same, cv2.imencode(".png", img)[1].tobytes(), words))
    return out


def trusted(why):
    return not any(s in why.lower() for s in ("garbled", "scan", "no text", "letters", "unreadable"))


def differing(a, b):
    """The words of b that differ from a, when that explains every difference in the picture; else None."""
    if not a[5] or not b[5] or not (trusted(a[2]) and trusted(b[2])):
        return None
    ia, ib = (cv2.imdecode(np.frombuffer(x[4], np.uint8), 0) for x in (a, b))
    if ia.shape != ib.shape:
        return None
    sa, sb = set(a[5]), set(b[5])
    odd = (sa ^ sb)
    if not odd or len(sb - sa) > 40 or len(odd) > 0.25 * len(sb) + 10:
        return None
    d = cv2.absdiff(ia, ib) > 40
    for (x0, y0, x1, y1), _ in odd:
        d[max(0, int(y0 * K) - 2):int(y1 * K) + 3, max(0, int(x0 * K) - 2):int(x1 * K) + 3] = False
    return [w for w in b[5] if w in sb - sa] if int(d.sum()) == 0 else None


if __name__ == "__main__":
    db = sqlite3.connect(f"file:{sys.argv[1] if len(sys.argv) > 1 else DB}?mode=ro", uri=True)
    todo = defaultdict(list)
    for rel, p, why in db.execute("select rel_path,page,why from pages where status != 'passed by code' order by rel_path,page"):
        if not left_out(rel)(p):
            todo[rel].append((p, why or ""))
    groups, rows, near = {}, [], defaultdict(list)
    with ProcessPoolExecutor(4) as pool:
        for found in pool.map(look, todo.items(), chunksize=4):
            for x in found:
                if x[3] in groups:
                    rows.append((x[0], x[1], "same", *groups[x[3]], ""))
                    continue
                img = cv2.imdecode(np.frombuffer(x[4], np.uint8), 0)
                key = (img.shape, tuple(w[1] for w in x[5][:0]), len(x[5]) // 1000)
                first = None
                mine = {w[1] for w in x[5]}
                for g in near[key]:
                    if len(mine & g[6]) > 0.8 * max(len(mine), len(g[6]), 1) and (w := differing(g, x)) is not None:
                        first = g
                        rows.append((x[0], x[1], "parts", g[0], g[1], " | ".join(t for _, t in w)[:300]))
                        break
                if first is None:
                    rows.append((x[0], x[1], "different", x[0], x[1], ""))
                    near[key].append((*x, mine))
                    groups[x[3]] = (x[0], x[1])
                else:
                    groups[x[3]] = (first[0], first[1])
    with open(HOME / "planning/same_pages.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["rel_path", "page", "kind", "read_rel_path", "read_page", "differing_words"])
        w.writerows(rows)
    n = {k: sum(r[2] == k for r in rows) for k in ("different", "parts", "same")}
    print(len(rows), "pages waiting:", n)
