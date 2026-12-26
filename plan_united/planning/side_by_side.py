"""side_by_side.py OUT.png document/page-001 ...   the PDF page beside the final HTML, for checking by eye"""
import sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from playwright.sync_api import sync_playwright
OUT = Path(__file__).parent.parent / "out"
cols = []
with sync_playwright() as p:
    b = p.chromium.launch(); tab = b.new_page(viewport={"width": 820, "height": 1000})
    for d in sys.argv[2:]:
        tab.goto((OUT / d / "page.html").as_uri()); tab.screenshot(path="/tmp/_s.png" if False else str(OUT / "_s.png"), full_page=True)
        a, c = Image.open(OUT / d / "source.png").convert("RGB"), Image.open(OUT / "_s.png").convert("RGB")
        h = 760; pair = [x.resize((int(x.width * h / x.height), h)) if x.height > x.width else x.resize((600, int(600 * x.height / x.width))) for x in (a, c)]
        cols.append(pair)
    b.close()
(OUT / "_s.png").unlink()
w = sum(x.width + 6 for c in cols for x in c); o = Image.new("RGB", (w, 770), "red"); x = 0
for c in cols:
    for im in c: o.paste(im, (x, 0)); x += im.width + 6
o.save(sys.argv[1])
