"""One file for the person: the printed page beside our version, for 25 random finished pages, 7 of them with a diagram or picture.

    python check_file.py OUT.html
"""
import base64
import html
import json
import random
import sys
from pathlib import Path

import pymupdf

import opus_run as O
from config import PDFS
from page_html import body_html

STYLE = """body{font:14px/1.45 -apple-system,"Segoe UI",sans-serif;margin:0;padding:20px;color:#111;background:#f4f4f4}h2{font-size:15px;margin:0 0 8px}
section{background:#fff;padding:14px;margin:0 0 22px;border:1px solid #ddd}.two{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:start}img{width:100%;border:1px solid #ccc}
article{overflow-x:auto}article h1{font-size:1.4em}article h2{font-size:1.2em}article h3{font-size:1.05em}ul{list-style:none;padding-left:1.4em}li{position:relative}li>.m{position:absolute;left:-1.3em}
table{border-collapse:collapse;margin:.6em 0;width:100%;font-size:13px}td,th{border:1px solid #999;padding:3px 6px;vertical-align:top;text-align:left}footer{color:#666;border-top:1px solid #ccc;margin-top:1em}"""


def drawn(r):
    with pymupdf.open(PDFS.parent / r["rel_path"]) as d:
        p = d[r["page"] - 1]
        big = max((abs(pymupdf.Rect(i["bbox"])) for i in p.get_image_info()), default=0) / abs(p.rect)
        return big > 0.15 or sum(1 for x in p.get_cdrawings() for i in x["items"] if i[0] == "c") > 60


rows = [r for r in O.pages_of(O.SAMPLE) if (r["folder"] / "blocks.json").exists()]
random.Random(25).shuffle(rows)
pics = [r for r in rows if drawn(r)][:7]
pick = [r for r in rows if r not in pics][:25 - len(pics)] + pics
random.Random(1).shuffle(pick)
out = []
for n, r in enumerate(pick, 1):
    with pymupdf.open(PDFS.parent / r["rel_path"]) as d:
        img = base64.b64encode(d[r["page"] - 1].get_pixmap(dpi=100).tobytes("jpg", jpg_quality=75)).decode()
    blocks = json.loads((r["folder"] / "blocks.json").read_text())
    flag = json.loads((r["folder"] / "check.json").read_text())["status"] == "needs a person"
    out.append(f'<section><h2>{n} of {len(pick)}: {html.escape(Path(r["rel_path"]).name)}, page {r["page"]}{" (diagram or picture)" if r in pics else ""}{" (flagged for you)" if flag else ""}</h2>'
               f'<div class="two"><img src="data:image/jpeg;base64,{img}" alt="printed page"><article>{body_html(blocks)}</article></div></section>')
    print(n, r["folder"].parent.name[:40], r["page"], r["type"], "picture" if r in pics else "")
Path(sys.argv[1]).write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><title>25 pages to check</title><style>{STYLE}</style><p><b>Left: the printed page. Right: what Opus made of it.</b> '
                             "Reply with the numbers of the pages that have a wrong value, a missing row or missing text.</p>" + "\n".join(out), encoding="utf-8")
