"""Joined letters such as the "ti" in "Dysfunction", which some PDFs store as one shape without saying which letters it is (the text then has a replacement mark). No dictionary, no model.

    python joined_letters.py            shows what each shape was found to be
    python joined_letters.py --save     writes the letters into the pages (the old version stays in <page>/before-letters/)

A shape is a number in one font of one document, so it is the same letters everywhere. It is read in three ways, which must agree:
    1. the picture of each word that holds it is read with tesseract; all other letters of the word must be as stored, and what stands at the mark is a vote
    2. every vote of that shape is the same, from at least two different words, or from one word if a sister font of the document says the same
    3. the shape is as wide as the letters it stands for, measured in the same font
The full font, if this computer has it (Calibri comes with Word), says in its own table which letters a shape number stands for. Then that table
and at least one picture must agree. Without the font, 1 to 3 decide.
A shape that fails stays as it is and is reported.
"""
import collections
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf

from config import HOME, PDFS
from page_html import page_html
from read_pymupdf import words_on

MARK = "\ufffd"
JOINED = "ffi|ffl|fft|tti|fti|ti|tt|tf|ft|ff|fi|fl|fj|Th"


def pages():
    """Hard and passed pages of batch 2 in which a mark stands inside a word."""
    out = collections.defaultdict(list)
    for r in csv.DictReader(open(HOME / "planning/hard_causes.csv", encoding="utf-8-sig")):
        f = HOME / "out_batch2" / r["document"] / f"page-{int(r['page']):03d}/blocks.json"
        if re.search(f"[A-Za-z]{MARK}|{MARK}[a-z]", f.read_text(encoding="utf-8")):
            out[r["rel_path"], r["document"]].append(int(r["page"]))
    return out


def words_with_marks(page):
    """(word, box, [(font, shape number, width in units of the letter size)]) and the widths of the plain letters of each font."""
    marks, widths = [], collections.defaultdict(dict)
    for s in page.get_texttrace():
        for uni, gid, origin, box in s["chars"]:
            if uni == 0xFFFD:
                marks.append((s["font"], gid, (box[2] - box[0]) / s["size"], (box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
            elif uni < 128:
                widths[s["font"]][chr(uni)] = (box[2] - box[0]) / s["size"]
    out = []
    for w in words_on(page)[0]:
        if MARK in w[4]:
            inside = sorted((m for m in marks if w[0] - .5 <= m[3] <= w[2] + .5 and w[1] <= m[4] <= w[3]), key=lambda m: m[3])
            if len(inside) == w[4].count(MARK):
                out.append((w[4], w[:4], [m[:3] for m in inside]))
    return out, widths


def seen(page, box):
    with tempfile.NamedTemporaryFile(suffix=".png") as t:
        page.get_pixmap(dpi=400, clip=pymupdf.Rect(box) + (-3, -1, 3, 1)).save(t.name)
        return subprocess.run(["tesseract", t.name, "-", "--psm", "7"], capture_output=True, text=True).stdout.strip()


def own_table(font, cache={}):
    """{shape number: letters} from the full font's table of joined letters."""
    from fontTools.ttLib import TTFont
    name = {"Calibri": "Calibri", "Calibri-Bold": "Calibrib", "Calibri-Italic": "Calibrii", "Calibri-BoldItalic": "Calibriz"}.get(font)
    f = Path(f"/Applications/Microsoft Word.app/Contents/Resources/DFonts/{name}.ttf")
    if font not in cache:
        cache[font] = {}
        if name and f.exists():
            t = TTFont(f)
            plain = {v: chr(k) for k, v in t.getBestCmap().items() if k < 128}
            for look in t["GSUB"].table.LookupList.Lookup:
                for st in look.SubTable:
                    st = getattr(st, "ExtSubTable", st)
                    for a, ls in getattr(st, "ligatures", {}).items():
                        for l in ls:
                            letters = [plain.get(x) for x in (a, *l.Component)]
                            if all(letters):
                                cache[font][t.getGlyphID(l.LigGlyph)] = "".join(letters)
    return cache[font]


same = lambda s: s.replace("‐", "-").replace("–", "-").replace("’", "'")  # noqa: E731


def shapes(rel, numbers):
    votes, wide, letters, found = collections.defaultdict(lambda: collections.defaultdict(set)), {}, collections.defaultdict(dict), {}
    with pymupdf.open(PDFS.parent / rel) as d:
        for n in numbers:
            ws, w = words_with_marks(d[n - 1])
            for f, x in w.items():
                letters[f].update(x)
            for word, box, ms in ws:
                found.setdefault(n, []).append((word, [m[:2] for m in ms]))
                for f, g, x in ms:
                    wide[f, g] = x
                core = re.sub(r"^[^\w�]+|[^\w�]+$", "", same(word))
                m = re.search("".join(f"({JOINED})" if c == MARK else re.escape(c) for c in core), same(seen(d[n - 1], box)))
                if m:
                    for k, got in zip(ms, m.groups()):
                        votes[k[:2]][got].add(word)
    sure, open_ = {}, {}
    for k, x in wide.items():
        v = votes[k]
        best = next(iter(v)) if len(v) == 1 else None
        wide_as = lambda t: all(c in letters[k[0]] for c in t) and abs(sum(letters[k[0]][c] for c in t) - x) < 0.12 * x  # noqa: E731
        sister = best and any(o != k and o[1] == k[1] and set(votes[o]) == {best} for o in wide)
        table = own_table(k[0]).get(k[1])
        if table and set(v) == {table}:
            sure[k] = table
        elif not table and best and wide_as(best) and (len(v[best]) > 1 or sister):
            sure[k] = best
        else:
            open_[k] = {"font table": table, **{a: sorted(b)[:4] for a, b in v.items()}}
    return sure, open_, found, votes


def main(save):
    for (rel, doc), numbers in pages().items():
        sure, open_, found, votes = shapes(rel, numbers)
        print("\n" + rel.rsplit("/", 1)[-1], numbers)
        for k, l in sure.items():
            print("  ", k, "=", l, "from", len(votes[k][l]), "different words")
        for k, v in open_.items():
            print("   not sure:", k, v, [w for ws in found.values() for w, ms in ws if k in ms][:4])
        for n in numbers:
            new = {}
            for word, ms in found.get(n, []):
                if all(k in sure for k in ms):
                    it = iter(ms)
                    new.setdefault(word, set()).add("".join(sure[next(it)] if c == MARK else c for c in word))
            new = {a: b.pop() for a, b in new.items() if len(b) == 1}
            folder = HOME / "out_batch2" / doc / f"page-{n:03d}"
            blocks = json.loads((folder / "blocks.json").read_text(encoding="utf-8"))
            fix = lambda t: re.sub(rf"\S*{MARK}\S*", lambda m: new.get(m[0], m[0]), t) if isinstance(t, str) else t  # noqa: E731
            before = json.dumps(blocks, ensure_ascii=False).count(MARK)
            for b in blocks:
                b["text"] = fix(b.get("text"))
                if b.get("rows"):
                    b["rows"] = [[fix(c) for c in r] for r in b["rows"]]
            text = json.dumps(blocks, ensure_ascii=False)
            print("   page", n, "marks before and after:", before, text.count(MARK), sorted(new.items())[:40])
            if save and text.count(MARK) < before:
                old = folder / "before-letters"
                if not old.exists():
                    old.mkdir()
                    for f in ("blocks.json", "page.html"):
                        shutil.copy2(folder / f, old / f)
                (folder / "blocks.json").write_text(text, encoding="utf-8")
                (folder / "page.html").write_text(page_html(blocks, Path(rel).stem, n), encoding="utf-8")


if __name__ == "__main__":
    main("--save" in sys.argv)
