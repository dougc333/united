"""Blocks of a page: HTML for a model, the reader's JSON in our own form, and the checks by code.

Copied from plan_united/src/read_hard.py and opus_run.py.
"""
import collections
import json
import re
import unicodedata

from table_harness.page_html import LEFT, UP, page_html

QUESTIONS = ("words", "numbers", "complete", "order", "levels", "table_grid", "table_cells")
KINDS = ("heading", "paragraph", "item", "table", "footer")
tokens = lambda s: re.findall(r"[^\W_]+", s or "")  # noqa: E731
squash = lambda s: "".join(tokens(s)).casefold()  # noqa: E731
numbers = lambda words: [w for w in words if any(c.isdigit() for c in w)]  # noqa: E731


def plain(blocks):
    html = page_html(blocks, "", 1)
    html = html[html.index("<article"):html.index("</article>") + 10]
    return re.sub(r"</(tr|p|li|h\d|ul|table|footer|figure)>\s*", r"</\1>\n", re.sub(r' data-(?:box|size|page)="[^"]*"', "", html))


def finish(raw):
    """The reader's blocks in our own form."""
    out = []
    for b in raw:
        if not isinstance(b, dict) or b.get("type") not in KINDS:
            continue
        new = {"type": b["type"], "text": " ".join(str(b.get("text") or "").split()), "box": None, "size": 0, "from": "harness"}
        if b["type"] == "table":
            rows = [["\n".join(" ".join(x.split()) for x in str(c or "").split("\n")) for c in r] for r in b.get("rows") or [] if isinstance(r, list) and r]
            if not rows:
                continue
            wide = max(map(len, rows))
            new.update(rows=[r + [""] * (wide - len(r)) for r in rows], text="")
        elif not new["text"]:
            continue
        elif b["type"] == "heading":
            new["level_set"] = min(3, max(1, int(b.get("level") or 2)))
        elif b["type"] == "item":
            new.update(level=min(4, max(1, int(b.get("level") or 1))), marker=str(b.get("marker") or "\u2022"))
        out.append({**new, "id": f"b{len(out) + 1}"})
    return out


def text_of(blocks):
    return " ".join([b.get("marker", "") + " " + b["text"] if b["type"] != "table" else " ".join(c for r in b["rows"] for c in r if c not in (LEFT, UP)) for b in blocks if b.get("text") or b.get("rows")])


# a note mark stands on its own: "rate¹", "rate1" and "rate 1" are the same print
_apart = lambda x: re.sub(r"(?<=[^\W\d_]{3})(?=\d{1,2}\b)|(?<=\b\d)(?=[^\W\d_]{4})", " ", unicodedata.normalize("NFKC", re.sub(r"[\u2070-\u2079\u00b9\u00b2\u00b3]+", lambda m: f" {m[0]} ", x)))  # noqa: E731
counted = lambda x: collections.Counter(t.casefold() for t in tokens(_apart(x)))  # noqa: E731


def by_code(blocks, printed):
    """Words and numbers against the PDF's own text. Not usable where that text is garbled or absent."""
    mine, own = counted(text_of(blocks)), counted(printed)
    if sum((mine & own).values()) < 0.6 * max(1, sum(mine.values())):
        return {"usable": False, "extra": [], "missing": []}
    a, b = squash(text_of(blocks)), squash(printed)
    return {"usable": True, "extra": sorted(w for w in mine - own if not (len(w) > 3 and w in b)), "missing": sorted(w for w in own - mine if not (len(w) > 3 and w in a))}


def times(quote, text):
    """How often these words stand in the text one after the other, as whole words."""
    q, t = [[w.casefold() for w in tokens(x)] for x in (quote, text)]
    return sum(t[n:n + len(q)] == q for n in range(len(t) - len(q) + 1)) if q else 0


def look_up(i, blocks, printed):
    """False claims of the judge: words it calls missing that are there, quotes that aren't in the HTML, or the PDF's text agrees with us."""
    if i.get("question") not in ("words", "numbers", "complete"):
        return "not checkable"
    p, s, text, own = squash(i.get("printed")), squash(i.get("shown")), squash(text_of(blocks)), squash(printed)
    if s and s not in text:
        return "false"
    if p and not s:  # called missing: false only if we have these words at least as often as the PDF does, since they can stand in another row too
        ours, theirs = times(i["printed"], text_of(blocks)), times(i["printed"], printed)
        if ours and ours >= theirs > 0:
            return "false"
    if p and p == s and i["question"] != "complete" and str(i["printed"]).split() == str(i["shown"]).split():
        return "false"
    if p and s and len(own) > 0.5 * len(text) and p not in own and s in own:
        return "false"
    return "stands"


def parse(text):
    a, b = text.find("{"), text.rfind("}")
    try:
        v = json.loads(text[a:b + 1], strict=False)
        return v if isinstance(v, dict) else None
    except ValueError:
        return None
