"""The free checks: does the HTML say exactly what the page prints? No AI.

The HTML is compared with pdfium, a different PDF reader from the one that made it, so one library's mistakes show up.
Cut down from errors_on() in geha/table_reviewer/server/page_text.py.
"""
import re
import unicodedata
from collections import Counter

import pymupdf
import pypdfium2 as pdfium
from lxml import html as lxml_html

from blocks import read_across
from read_pymupdf import FLAGS, hidden

_WORD = re.compile(r"[^\W_]+")
_GARBLED = re.compile(r"[\ufffd\ue000-\uf8ff]|\(cid:\d+\)|GLYPH<")
SCRIPTS = {"LATIN": "l", "ARABIC": "a", "CYRILLIC": "c", "CJK": "h", "HANGUL": "k", "MYANMAR": "m", "DEVANAGARI": "d", "HEBREW": "b", "ETHIOPIC": "e", "GUJARATI": "g", "THAI": "t", "KHMER": "r", "BENGALI": "n"}


def second_reading(page_pdf):
    """The page's text as pdfium reads it."""
    pdf = pdfium.PdfDocument(str(page_pdf))
    try:
        text = pdf[0].get_textpage().get_text_bounded()
    finally:
        pdf.close()
    with pymupdf.open(page_pdf) as doc:
        for *_, unseen in hidden(doc[0]):
            for w in unseen.split():
                text = re.sub(rf"(?<!\S){re.escape(w)}(?!\S)", "", text, count=1)
        # pdfium drops printed words whose spoken description is empty. PyMuPDF can be told to ignore those descriptions.
        obeyed, ignored = (Counter(words(doc[0].get_text(flags=f))) for f in (FLAGS & ~pymupdf.TEXT_IGNORE_ACTUALTEXT, FLAGS))
        lost = ignored - obeyed
        if lost:
            text += " " + " ".join((lost & (ignored - Counter(words(text)))).elements())
    return re.sub(r"[\ufffe\x02\u00ad]\s*", "", text)  # pdfium marks a soft hyphen at a line's end this way


def html_text(page_html):
    """The words a reader of the HTML sees, one line per element. Bullets and numbers are left out."""
    tree = lxml_html.fromstring(page_html)
    for br in tree.iter("br"):
        br.tail = " " + (br.tail or "")
    out = []
    for e in tree.xpath("//h1|//h2|//h3|//p|//li|//td|//th|//footer|//aside"):
        out.append(" ".join("".join(e.xpath(".//text()[not(parent::span[@class='m'])]")).split()))
    return "\n".join(o for o in out if o)


def markers(page_html):
    return " ".join(lxml_html.fromstring(page_html).xpath("//span[@class='m']/text()"))


def _norm(text):
    text = unicodedata.normalize("NFKC", text.replace("\u2019", "'").replace("\u00ad", ""))
    # Arabic lam-alef is one printed sign. PDF readers give its two letters in either order, so compare them in one order.
    return re.sub("\u0644([\u0627\u0623\u0625\u0622])", "\\1\u0644", text)


def words(text):
    return _WORD.findall(_norm(text))


def letters(text):
    return Counter("".join(words(text)))


def mixed_words(text):
    """Words holding letters of two scripts, or Latin capitals inside an Arabic word: a sign of a broken font."""
    out = []
    for w in _WORD.findall(text):
        kinds = {SCRIPTS.get(unicodedata.name(c, "?").split()[0]) for c in w if c.isalpha()} - {None}
        if len(kinds) > 1 and "h" not in kinds and "k" not in kinds:
            out.append(w)
    return out


def broken_words(text):
    """Words no correct text has: starting with a vowel sign (old Burmese and Indic fonts stored in drawing order),
    or Arabic letters standing alone."""
    ws = text.split()
    marks = [w for w in ws if unicodedata.category(w[0]).startswith("M") and len(w) > 1]
    alone = [w for w in ws if len(w) == 1 and "\u0621" <= w <= "\u06d2" and w not in "\u0648\u0623\u0627"]
    return (marks if len(marks) >= 4 else []) + (alone if len(alone) >= 5 else [])


def check(page_pdf, page_html, blocks, printed=None):
    """What is wrong with this page's HTML. `fail` is what must be fixed, `hints` is for the reviewer to look at."""
    printed = second_reading(page_pdf) if printed is None else printed
    shown = html_text(page_html)
    marks = markers(page_html).replace("\u25e6", "o")  # an "o" bullet is a letter to the PDF
    a, b = Counter(words(printed)), Counter(words(shown))
    joined_shown, joined_printed = "".join(words(shown + " " + marks)), "".join(words(printed))
    spare = Counter(words(marks))
    found = lambda w, text: (len(w) > 3 or w[0] > "\u2e80") and w in text  # Chinese, Japanese and Korean lines break anywhere  # noqa: E731
    missing = [w for w in ((a - b) - spare).elements() if not found(w, joined_shown)]
    extra = [w for w in (b - a).elements() if not found(w, joined_printed)]
    # Letters are compared too: the two readers may put spaces in different places, which is no loss.
    la, lb = letters(printed), letters(shown + " " + marks)
    total = max(1, sum(la.values()), sum(lb.values()))
    lost, added = sum((la - lb).values()) / total, sum((lb - la).values()) / total
    garbled = _GARBLED.findall(shown)
    latin = sum(c.isascii() and c.isalpha() for c in shown)
    glued = [w for w in re.findall(r"[^\W\d_]{4,}", shown) if latin > 0.6 * total and (len(w) > 28 or re.search(r"[a-z]{4,}[A-Z][a-z]{3,}", w)) and not re.match(r"(United|My|Health)", w)] if latin else []
    spelled = re.findall(r"(?:\b[A-Za-z] ){5,}", shown)
    wide = [w for w in _WORD.findall(shown) if len(w) > 30] if latin < 0.6 * total else []
    out = {
        "words": sum(b.values()), "lost": round(lost, 4), "added": round(added, 4), "missing": missing[:60], "extra": extra[:60],
        "garbled": len(garbled), "mixed": mixed_words(shown)[:20], "glued": glued[:20], "spelled": spelled[:5],
        "misplaced": misplaced(blocks), "read_across": [(b.get("text") or "")[:40] for b in read_across(blocks)],
    }
    fail = []
    if total < 15 and not blocks:
        fail.append("no text")
    if len(garbled) > 0.003 * total or broken_words(shown):
        fail.append("garbled letters")
    if len(out["mixed"]) >= 3 and not wide:
        fail.append("letters of two scripts in one word")
    if lost > 0.01 and len(missing) > 2:
        fail.append("words missing")
    if garbled:  # letters nobody can read are compared by eye, not by count
        out["garbled"] = len(garbled)
    if added > 0.01 and len(extra) > 2:
        fail.append("words added")
    if spelled:
        fail.append("words broken into letters")
    if out["read_across"]:
        fail.append("columns read across")
    out["fail"] = fail
    return out


def misplaced(blocks):
    """Paragraphs read in an order the page's columns can't explain: going up the page without moving to another column."""
    out, last = [], None
    for b in blocks:
        if not b.get("box") or b["type"] in ("footer", "watermark"):
            continue
        x0, y0, x1, y1 = b["box"]
        if last:
            lx0, ly0, lx1, _ = last["box"]
            overlap = min(x1, lx1) - max(x0, lx0)
            if y1 < ly0 - 2 and overlap > 0.5 * min(x1 - x0, lx1 - lx0):
                out.append(b["id"])
        last = b
    return out


def score(result):
    """Lower is better. Used to keep the best version of a page."""
    return (len(result["fail"]), result["garbled"], round(result["lost"] + result["added"], 3), len(result["misplaced"]))
