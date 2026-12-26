"""What a model may see of a page: pictures of an area, and the words the PDF stores there.

Rendering runs in a process of its own, because PyMuPDF is not safe in threads. The rules for hidden text are copied from
plan_united/src/read_pymupdf.py, the picture sizes from opus_run.py.
"""
import base64
import json
import subprocess
import sys

_CODE = r"""import base64, json, re, sys, pymupdf
FLAGS = pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_IGNORE_ACTUALTEXT
q = json.load(sys.stdin); d = pymupdf.open(q["pdf"]); d.select([q["page"] - 1]); p = d[0]; p.remove_rotation() if p.rotation else 0; r = p.rect
def hidden(page):
    pale = [s for b in page.get_text("dict", flags=FLAGS)["blocks"] for l in b.get("lines", []) for s in l["spans"] if s["text"].strip() and (min(s["color"] >> 16 & 255, s["color"] >> 8 & 255, s["color"] & 255) > 235 or s.get("alpha", 255) == 0)]
    if not pale: return []
    pic, out = page.get_pixmap(dpi=100, colorspace=pymupdf.csGRAY, alpha=False), []
    g = pic.samples
    for s in pale:
        box = pymupdf.Rect(s["bbox"]) & page.rect
        x0, y0, x1, y1 = (int(v * 100 / 72) for v in box)
        rows = [g[y * pic.stride + max(0, x0):y * pic.stride + min(pic.width, x1 + 1)] for y in range(max(0, y0 + 1), min(pic.height, y1))]
        if any(rows) and min(map(min, filter(None, rows))) > 235: out.append(tuple(box))
    return out
h = hidden(p)
mid = lambda w: ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
words = [w for w in p.get_text("words") if r.contains(mid(w)) and not any(b[0] <= mid(w)[0] <= b[2] and b[1] <= mid(w)[1] <= b[3] for b in h)]
pics = []
for a, longest, dpi in q["views"]:
    c = pymupdf.Rect(r.x0 + r.width * a[0], r.y0 + r.height * a[1], r.x0 + r.width * a[2], r.y0 + r.height * a[3])
    pics.append(base64.b64encode(p.get_pixmap(dpi=max(20, min(dpi, int(longest * 72 / max(c.width, c.height)))), clip=c).tobytes("png")).decode())
print(json.dumps({"pics": pics, "text": p.get_text(), "size": [r.width, r.height], "words": [[round(w[0] / r.width, 3), round(w[1] / r.height, 3), round(w[2] / r.width, 3), round(w[3] / r.height, 3), w[4]] for w in words]}))"""

PAGE = [([0, 0, 1, 1], 1200, 110), ([0, 0, 1, .54], 1560, 200), ([0, .46, 1, 1], 1560, 200)]
NAMES = ("The page:", "Upper part:", "Lower part:")
say = lambda s: {"type": "text", "text": s}  # noqa: E731
image = lambda b: {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b}}  # noqa: E731


class PdfPage:
    """One page of a PDF. Areas are [x0, y0, x1, y1] as shares of the page, from 0 to 1."""

    def __init__(self, pdf, page):
        self.pdf, self.page = str(pdf), page
        got = self._ask(PAGE)
        self.pics, self.stored, self.size = got["pics"], got["text"], got["size"]
        self.words = got["words"]
        self.seen = " ".join(w[4] for w in self.words)

    def _ask(self, views):
        r = subprocess.run([sys.executable, "-c", _CODE], input=json.dumps({"pdf": self.pdf, "page": self.page, "views": views}), capture_output=True, text=True, check=True)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def whole(self):
        return [x for t, b in zip(NAMES, self.pics) for x in (say(t), image(b))]

    def view(self, area):
        return image(self._ask([(area, 1200, 260)])["pics"][0])

    def words_in(self, area):
        return [w for w in self.words if area[0] <= (w[0] + w[2]) / 2 <= area[2] and area[1] <= (w[1] + w[3]) / 2 <= area[3]]
