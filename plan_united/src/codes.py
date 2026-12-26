"""Numbers and codes the AI wrote, checked against the PDF's own text.

An AI that reads from a picture can write 08640 for 80840. Every word with a digit, and every code in capitals, must be printed on the page.
snap(): a near match becomes the printed value, if exactly one printed value is meant. Whatever is left is returned, and the page can't pass with it.
"""
import re
import unicodedata

import pymupdf

from page_html import LEFT, UP

_TOKEN = re.compile(r"[^\s,;:()\[\]|/\u2022]+(?:/[\d]+)*")
_EDGE = ".,;:!?*\u2020\u2021\u00b9\u00b2\u00b3\u2070-\u2079\"'\u201c\u201d\u2018\u2019\u00ae\u2122()"


def _tokens(text):
    return [w for w in (t.strip(_EDGE) for t in _TOKEN.findall(text)) if w]


def _code(w):
    if re.fullmatch(r"[^\W\d_]{3,}[.!?\u201d\u2019\"]*\d{1,2}", w) and not w[:3].isupper() or re.search(r"[\u0600-\u06ff\u0e00-\u109f\u3000-\u9fff\uac00-\ud7af]", w):
        return False  # a word with its footnote number, or a script without spaces
    return any(c.isdigit() for c in w) or (len(w) >= 4 and w.isupper() and not re.search(r"[AEIOU]", w))


def _far(a, b):
    """Edit distance; two swapped signs count once."""
    d = [[i + j if i * j == 0 else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[len(a)][len(b)]


def _squeeze(s):
    return "".join(c for c in unicodedata.normalize("NFKC", s).casefold() if c.isalnum())


_RAISED = re.compile("[\u00b9\u00b2\u00b3\u2070-\u2079]+")


def printed_text(page_pdf, second=""):
    """All text both PDF readers find on the page."""
    with pymupdf.open(page_pdf) as doc:
        page = doc[0]
        return " ".join([second, page.get_text(), *(str(w.field_value or "") for w in page.widgets() or [])])


def snap(blocks, printed):
    """(new blocks, [(written, printed)], [values that are not printed])"""
    printed = unicodedata.normalize("NFKC", printed)
    there = _tokens(printed)
    known, all_of_it = {t.casefold() for t in there}, _squeeze(printed)
    before = {}  # each printed code with the words printed before it
    for i, t in enumerate(there):
        if _code(t):
            before.setdefault(t, set()).add(there[i - 1].casefold() if i else "")
    texts = [_RAISED.sub(" ", c) for b in blocks for c in ([c for r in b["rows"] for c in r if c not in (LEFT, UP)] if b["type"] == "table" else [b.get("text") or ""])]
    shown = {t.casefold() for x in texts for t in _tokens(x)}
    swap, left = {}, []
    for x in texts:
        ts = _tokens(x)
        for i, t in enumerate(ts):
            if not _code(t) or t.casefold() in known or t in swap or t in left:
                continue
            if len(_squeeze(t)) >= 4 and _squeeze(t) in all_of_it:
                continue  # the same signs, spaced or joined another way
            if len(_squeeze(t)) < 4:
                if _squeeze(t) not in all_of_it:
                    left.append(t)
                continue
            limit = 1 if len(t) < 5 else 2
            near = [p for p in before if p.casefold() not in shown and abs(len(p) - len(t)) <= limit and t[0].isalpha() == p[0].isalpha() and _far(t, p) <= limit]
            same = [p for p in near if (ts[i - 1].casefold() if i else "") in before[p]]
            pick = near if len(near) == 1 else same
            if len(pick) == 1:
                swap[t] = pick[0]
            else:
                left.append(t)
    if not swap:
        return blocks, [], left
    rx = re.compile("|".join(rf"(?<![\w]){re.escape(t)}(?![\w])" for t in sorted(swap, key=len, reverse=True)))
    put = lambda s: rx.sub(lambda m: swap[m.group()], s)  # noqa: E731
    new = [{**b, "rows": [[c if c in (LEFT, UP) else put(c) for c in r] for r in b["rows"]]} if b["type"] == "table" else {**b, "text": put(b["text"])} if b.get("text") else b for b in blocks]
    return new, sorted(swap.items()), left
