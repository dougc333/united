"""One file for the person: each figure of a list, step by step.   python figures_file.py LIST.csv [LIST.csv ...] OUT.html"""
import base64
import html
import io
import json
import sys
from pathlib import Path

from PIL import Image

import opus_run as O
from page_html import body_html

CSS = """body{font:14px/1.45 -apple-system,"Segoe UI",sans-serif;margin:0;padding:20px;color:#111;background:#f4f4f4}section{background:#fff;padding:14px;margin:0 0 22px;border:1px solid #ddd}h2{font-size:16px;margin:0 0 8px}h4{margin:14px 0 4px}
.three{display:grid;grid-template-columns:1fr 1fr 1fr;gap:18px;align-items:start}.three>div{overflow-x:auto;min-width:0}img{max-width:100%;border:1px solid #ccc}figure{margin:0}.f{zoom:.5}table{border-collapse:collapse;width:100%;font-size:12px}td,th{border:1px solid #999;padding:2px 5px;text-align:left;vertical-align:top}"""


def jpg(f, width):
    im = Image.open(f).convert("RGB")
    im.thumbnail((width, 4000))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


out = []
for file in sys.argv[1:-1]:
    for r in O.pages_of(file):
        d = r["folder"] / "figures"
        s = f'<section><h2>{html.escape(Path(r["rel_path"]).name)}, page {r["page"]}</h2><h4>1. The boxes on the page</h4><img src="{jpg(d / "boxes.png", 520)}" alt="page with boxes">'
        for c in json.loads((d / "check.json").read_text()):
            f = d / c["folder"]
            inner = (f / "figure.html").read_text().split("<body>")[1].split("</body>")[0]
            s += f'<div class="three"><div><h4>2. Inside the box</h4><img src="{jpg(f / "crop.png", 700)}" alt="figure"></div><div><h4>3. Rebuilt as HTML</h4><div class="f">{inner}</div></div><div><h4>4. The table</h4>{body_html(json.loads((f / "table.json").read_text()))}</div></div>'
        out.append(s + "</section>")
Path(sys.argv[-1]).write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Figures step by step</title><style>{CSS}</style><p><b>Each figure step by step.</b> Values with "about" are measured from the drawing, because the page doesn\'t print them.</p>' + "".join(out), encoding="utf-8")
