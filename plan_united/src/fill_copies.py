"""One reading for several near copies: the reading of the first page, with the other page's own words put in. No AI.

    fill(blocks, first_words, own_words) -> (blocks, "") or (None, why)

same_pages.py has shown that the two pictures are equal except where the differing words stand. Each differing run of words is looked up in the
reading. It is replaced only if its place is certain: it occurs there as often as on the page, or the words around it settle which one it is.
At the end the words that changed in the reading must be exactly the words that changed on the page. Otherwise the page needs its own reading.
"""
import copy
import re
from collections import Counter
from difflib import SequenceMatcher

from page_html import LEFT, UP

CUT, GAP = " \x1f ", r"[\s\x1f]"


def _cells(blocks):
    """Every piece of text: (get, set)."""
    for b in blocks:
        if b["type"] == "table":
            for r in b["rows"]:
                for j, c in enumerate(r):
                    if c not in ("", LEFT, UP):
                        yield r, j
        elif b.get("text"):
            yield b, "text"


def _joined(words, was):
    """The new words, with cut words joined if the reading joined them in the old ones."""
    text = " ".join(words)
    return re.sub(r"(?<=\w)- (?=\w)", "-", text) if re.search(r"\w-\w", was) and not re.search(r"\w- ", was) else text


def words_of(page):
    """The page's words in the order the PDF stores them, which goes cell by cell; not line by line across the columns."""
    return [Word(w[4], w) for w in page.get_text("words")]


class Word(str):
    """A word that knows where it stands."""
    def __new__(cls, text, at):
        w = super().__new__(cls, text)
        w.at = at
        return w


def _near(a, b):
    """b goes on where a stops: the next word on the line, or the next line of the same piece of text. Otherwise a cell may end between them."""
    a, b = a.at, b.at
    high = max(a[3] - a[1], b[3] - b[1])
    if abs(a[3] - b[3]) < 0.5 * high:
        return -1 <= b[0] - a[2] < 0.7 * high
    return a[5] == b[5] and 0 < b[3] - a[3] < 1.7 * high


def _one_piece(words, i, j):
    return all(_near(words[k], words[k + 1]) for k in range(i, j))


def _count(words):
    return Counter(w for t in words for w in re.findall(r"[^\s-]+|-", t))


def _pattern(words):
    """Finds the words, also over a cell border, and also where a cut word ("SC-" / "S002") was joined."""
    return "".join(re.escape(w) + ("" if n == len(words) - 1 else GAP + "*" if w.endswith("-") else GAP + "+") for n, w in enumerate(words))


def _pieces(words, i, j):
    """The run i:j cut where a cell may end."""
    cuts = [i, *(k + 1 for k in range(i, j - 1) if not _near(words[k], words[k + 1])), j]
    return list(zip(cuts, cuts[1:]))


def _changes(first, own):
    """What differs, cell by cell: a run over several cells is cut into one change a cell when both pages have the same number of pieces."""
    for op, a0, a1, b0, b1 in SequenceMatcher(None, first, own, autojunk=False).get_opcodes():
        if op == "replace":
            a, b = _pieces(first, a0, a1), _pieces(own, b0, b1)
            if len(a) == len(b):
                yield from ((op, *x, *y) for x, y in zip(a, b) if first[slice(*x)] != own[slice(*y)])
                continue
        if op != "equal":
            yield op, a0, a1, b0, b1


def fill(blocks, first, own):
    """first, own: words_of() the two pages."""
    new = copy.deepcopy(blocks)
    places = list(_cells(new))
    # the whole reading as one text, with a mark between cells and blocks
    text = CUT.join(o[k] for o, k in places)
    before, edits = _count([text.replace(CUT, " ")]), []
    for op, a0, a1, b0, b1 in _changes(first, own):
        done = False
        # new words that run over into another cell, or stand apart from the word they would be put behind: their cell isn't certain
        sides = lambda w, i, j: (i > 0 and _near(w[i - 1], w[i]), j < len(w) and _near(w[j - 1], w[j]))  # noqa: E731
        if b1 > b0 and (not _one_piece(own, b0, b1 - 1) or a1 == a0 and not sides(own, b0, b1)[0] or a1 > a0 and sides(first, a0, a1) != sides(own, b0, b1)) or a1 > a0 and not _one_piece(first, a0, a1 - 1):
            return None, f"runs over a cell border: {' '.join(first[a0:a1])[:50]!r} to {' '.join(own[b0:b1])[:50]!r}"
        for l, r in sorted(((l, r) for l in range(8) for r in range(8)), key=lambda x: (sum(x), abs(x[0] - x[1]))):
            if op != "replace" and l + r == 0 or a0 - l < 0 or b0 - l < 0 or a1 + r > len(first) or b1 + r > len(own):
                continue
            left, right = first[a0 - l:a0], first[a1:a1 + r]
            old = first[a0 - l:a1 + r]
            if sum(first[i:i + len(old)] == old for i in range(len(first) - len(old) + 1)) != 1:
                continue
            gap = lambda w: GAP + ("*" if w.endswith("-") else "+")  # noqa: E731
            middle = first[a0:a1]
            if middle:
                p = (_pattern(left) + gap(left[-1]) if left else r"(?:(?<![^\s\x1f])|(?<=-))") + "(" + _pattern(middle) + ")" + (gap(middle[-1]) + _pattern(right) if right else "" if middle[-1].endswith("-") else r"(?![^\s\x1f])")
            elif left:  # words were added: put them after the word on the left
                p = r"(?<![^\s\x1f])" + _pattern(left) + "()" + (gap(left[-1]) + _pattern(right) if right else r"(?![^\s\x1f])")
            else:
                continue
            hits = list(re.finditer(p, text))
            if len(hits) == 1 and CUT not in hits[0][1]:
                put = _joined(own[b0:b1], hits[0][1])
                edits.append((hits[0].start(1), hits[0].end(1), put if middle else " " + put))
                done = True
                break
        if not done:
            return None, f"place not certain: {' '.join(first[a0:a1])[:60]!r} to {' '.join(own[b0:b1])[:60]!r}"
    edits.sort(reverse=True)
    if any(x[0] < y[1] for x, y in zip(edits, edits[1:])):
        return None, "two changes overlap"
    for a, b, put in edits:
        text = text[:a] + put + text[b:]
    parts = text.split(CUT)
    if len(parts) != len(places):
        return None, "a cell was lost"
    for (o, k), t in zip(places, parts):
        o[k] = re.sub(r"  +", " ", t).strip()
    after, was, now = _count([text.replace(CUT, " ")]), _count(first), _count(own)
    if after - before != now - was or before - after != was - now:
        return None, "the changed words don't add up"
    return new, ""
