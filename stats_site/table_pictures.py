"""Makes one small picture of each type of table, and img/table-types.gif that goes through the main ones. Needs pymupdf and Pillow.

    /Users/dc/united/bin/py stats_site/table_pictures.py        after table_types.py"""
import json, os, sys
from pathlib import Path
import pymupdf
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("UNITED_ROOT", HERE.parent)); IMG = HERE / "img"
sys.path.insert(0, str(ROOT / "tables_vs_figures"))
from rules import look  # noqa: E402

W, H, BAR = 720, 500, 62
GROUP = {"provider": "Provider directory", "drug": "Drug list", "benefit": "Benefits and policies"}
IN_GIF = {"provider": 4, "drug": 5, "benefit": 9}   # the largest of each group


def font(size):
    for f in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"):
        if Path(f).exists(): return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def crop(t):
    """The part of the page where the table is, as wide as the page's text."""
    with pymupdf.open(ROOT / t["path"]) as d:
        p = d[t["page"] - 1]; r = p.rect; words = p.get_text("words")
        box = pymupdf.Rect(min(w[0] for w in words), min(w[1] for w in words), max(w[2] for w in words), max(w[3] for w in words))
        top = box.y0
        if not t["id"].startswith("provider"):
            tables = [x["box"] for x in look(p)["regions"] if x["kind"] == "table"]
            if tables: best = max(tables, key=lambda b: abs((b[2] - b[0]) * (b[3] - b[1]))); y = best[1] * r.height if best[3] <= 1.5 else best[1]; top = max(box.y0, y - 22)
        x0, x1 = max(r.x0, box.x0 - 12), min(r.x1, box.x1 + 12); high = (x1 - x0) * H / W
        top = max(r.y0, min(top - 8, max(r.y0, r.y1 - high))); clip = pymupdf.Rect(x0, top, x1, min(r.y1, top + high))
        z = 2 * W / clip.width; pix = p.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=clip, alpha=False)
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples); im = im.resize((W, round(im.height * W / im.width)), Image.LANCZOS)
    out = Image.new("RGB", (W, H), "white"); out.paste(im, (0, 0)); return out


def main():
    types = json.loads((HERE / "data/table_types.json").read_text(encoding="utf-8")); IMG.mkdir(exist_ok=True); frames = []
    big, small = font(21), font(15)
    for g in GROUP:
        for i, t in enumerate(types[g]):
            im = crop(t); im.save(IMG / f"{t['id']}.jpg", quality=82)
            if i < IN_GIF[g]:
                f = Image.new("RGB", (W, H + BAR), "#191919"); f.paste(im, (0, BAR)); d = ImageDraw.Draw(f)
                d.text((16, 9), f"{GROUP[g]}: {t['name']}", font=big, fill="white"); d.text((16, 37), f"{t['pages']:,} pages in {t['pdfs']} PDF{'s' if t['pdfs'] != 1 else ''}", font=small, fill="#c8c8c8"); frames.append(f)
    n = len(frames)
    for i, f in enumerate(frames): d = ImageDraw.Draw(f); d.text((W - 66, 37), f"{i + 1} of {n}", font=small, fill="#c8c8c8")
    pal = [f.quantize(96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames]
    pal[0].save(IMG / "table-types.gif", save_all=True, append_images=pal[1:], duration=2600, loop=0, optimize=False)
    print(n, "frames", round((IMG / "table-types.gif").stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__": main()
