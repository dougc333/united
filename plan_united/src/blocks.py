"""The block record every reader returns, and the rules that turn printed words into lines and paragraphs.

A word is (x0, y0, x1, y1, text, block, line, bold, size) in points from the page's top-left.
A block is a dict:
    id      "b7", unique on its page
    type    heading | paragraph | item | table | footer | watermark
    text    the wording (tables have rows instead: a list of lists of cell text)
    box     [x0, y0, x1, y1] on the page, or None when an AI added it without one
    size    font size, used to rank headings over the whole document
    level   for items: 1 is the outermost list
    marker  for items: the printed bullet or number

Line rules are cut down from geha/table_reviewer/server/text_lines.py.
"""
import re
from collections import Counter

BULLETS = "\u2022\u00b7\u25aa\u25cf\u25cb\u25e6\u2023\u25a0\u25a1\u2610\u2751\u27a2\u2713\u2714\uf0b7\uf0a7\uf0d8\uf076\uf0fc\uf06e\uf0a8\uf02d"
_NUMBER = re.compile(r"^(?:\(?(?:\d{1,2}|[a-zA-Z]|[ivxIVX]{1,4})[.)])$")
_ENDS = re.compile(r"[.!?:;。！？：]['\")\u201d\u2019]*$")


def is_marker(text):
    return text in BULLETS or text in ("o", "\u2013", "-", "\u2014", "*") or bool(_NUMBER.match(text))


def segments_of(words):
    """One entry per printed line, keeping apart pieces the PDF sets apart (columns, side headings)."""
    printed = {}
    for w in words:
        printed.setdefault((w[5], w[6]), []).append(w)
    lines = [_line(p) for ws in printed.values() for p in _cut_at_gaps(sorted(ws, key=lambda w: w[0]))]
    lines.sort(key=lambda s: (s["top"], s["left"]))
    # Pieces of one printed line that the PDF stored separately but set a normal space apart.
    out = []
    for s in lines:
        mate = next((o for o in reversed(out[-12:]) if _same_row(o, s) and -1 <= s["left"] - o["right"] <= 0.45 * s["size"]
                     and abs(o["size"] - s["size"]) < 1.5), None)
        mate = mate or next((o for o in reversed(out[-12:]) if _same_row(o, s) and abs(o["size"] - s["size"]) < 1.5 and _stretched(o, s, lines)), None)
        if mate:
            mate.update(_line(mate["words"] + s["words"]))
        else:
            out.append(s)
    for s in out:  # its page number is stored with it
        if re.search(r"\w.*(?:\.\s?){5,}\s*[\divxA-Z-]{1,6}$", s["text"]):
            s["contents"] = True
    # A contents line: "How we can help . . . . ." and its page number at the far right.
    for s in [s for s in out if re.search(r"(?:\.\s?){4,}$", s["text"])]:
        n = [o for o in out if o is not s and _same_row(o, s) and o["left"] > s["left"] and re.fullmatch(r"[\divxA-Z-]{1,6}", o["text"])]
        if n:
            n = min(n, key=lambda o: o["left"])
            out.remove(n)
            s.update(right=n["right"], words=s["words"] + n["words"], text=re.sub(r"\s*(?:\.\s?){4,}$", " ... ", s["text"]) + n["text"], contents=True)
    for s in [s for s in out if re.match(r"(?:\.\s?){4,}", s["text"])]:
        name = [o for o in out if o is not s and _same_row(o, s) and o["right"] <= s["left"] + 2]
        if name:
            name = max(name, key=lambda o: o["right"])
            out.remove(s)
            name.update(right=s["right"], words=name["words"] + s["words"], text=f"{name['text']} {s['text']}", contents=True)
    # A bullet or number stored apart from its text belongs to the nearest text on its right.
    alone = [s for s in out if len(s["words"]) == 1 and is_marker(s["text"])]
    for m in alone:
        beside = [s for s in out if s is not m and s not in alone and _same_row(m, s) and 0 < s["left"] - m["right"] < 60]
        if beside:
            t = min(beside, key=lambda s: s["left"])
            t.update(marker=m["text"], mark_left=m["left"])
            out.remove(m)
    for s in out:
        first = s["words"][0][4]
        if "marker" in s:
            continue
        if len(s["words"]) > 1 and is_marker(first):
            gap = s["words"][1][0] - s["words"][0][2]
            if first in BULLETS or _NUMBER.match(first) or gap > (0.2 if first == "\u2013" else 0.5) * s["size"]:  # a hyphen or "o" needs a visible gap
                s.update(marker=first, mark_left=s["left"], words=s["words"][1:])
                s.update(left=s["words"][0][0], text=_text(s["words"]))
        elif first[0] in BULLETS and len(first) > 1:  # the bullet is glued to its first word
            w = s["words"][0]
            s.update(marker=first[0], mark_left=s["left"], words=[(*w[:4], first[1:], *w[5:]), *s["words"][1:]])
            s["text"] = _text(s["words"])
    return sorted(out, key=lambda s: (s["top"], s["left"]))


def _stretched(a, b, lines):
    """Two pieces of one justified line: the gap is wider than a space, but the line above or below runs right through it."""
    gap = b["left"] - a["right"]
    if not 0 < gap <= 1.4 * a["size"]:
        return False
    return any(o is not a and o is not b and abs(o["size"] - a["size"]) < 0.5 and 0.7 * a["size"] < abs(o["top"] - a["top"]) < 1.7 * a["size"] and o["left"] < a["right"] - 2 * a["size"] and o["right"] > b["left"] + a["size"]
               and not any(min(q[0], b["left"]) - max(p[2], a["right"]) > 0.6 * gap for p, q in zip(o["words"], o["words"][1:])) for o in lines)


def _cut_at_gaps(words):
    parts = [[words[0]]]
    for a, b in zip(words, words[1:]):
        if b[0] - a[2] > max(2.2 * a[8], 14) and not (len(parts[-1]) == 1 and is_marker(a[4])):
            parts.append([])
        parts[-1].append(b)
    return parts


def _same_row(a, b):
    return abs((a["top"] + a["bottom"]) - (b["top"] + b["bottom"])) < 0.6 * max(a["bottom"] - a["top"], b["bottom"] - b["top"])


def _text(words):
    single = [len(w[4]) == 1 for w in words]
    if len(words) >= 6 and sum(single) >= 0.8 * len(words) and all(w[4].isalpha() or w[4] in "|&" for w in words):  # O F F I C E  O F
        gaps = sorted(b[0] - a[2] for a, b in zip(words, words[1:]))
        wide = 1.7 * max(gaps[len(gaps) // 2], 0.5)
        return words[0][4] + "".join((" " if b[0] - a[2] > wide else "") + b[4] for a, b in zip(words, words[1:]))
    out = ""
    for i, w in enumerate(words):
        tight = i and w[0] - words[i - 1][2] < 0.02 * w[8] and w[5:7] != words[i - 1][5:7]
        out += ("" if not i or tight else " ") + w[4]
    return out


def _line(words):
    words = sorted(words, key=lambda w: w[0])
    size = Counter()
    for w in words:
        size[round(w[8], 1)] += len(w[4])
    main = size.most_common(1)[0][0]
    level = [w for w in words if w[8] <= 1.5 * main] or words
    return {
        "words": words, "text": _text(words), "size": main,
        "left": words[0][0], "right": max(w[2] for w in words),
        "top": min(w[1] for w in level), "bottom": max(w[3] for w in level),
        "bold": sum(len(w[4]) for w in words if w[7]) > 0.9 * sum(len(w[4]) for w in words),
    }


def join(a, b):
    """Rejoin a wrapped line. A printed hyphen stays; Chinese and Japanese lines join without a space."""
    if not a:
        return b
    if a.endswith("\u00ad"):
        return a[:-1] + b
    wide = lambda c: "\u3000" <= c <= "\u9fff" or "\uff00" <= c <= "\uffef"  # noqa: E731
    if wide(a[-1]) and wide(b[0]):
        return a + b
    if re.search(r"\w[-\u2010\u2011/]$", a) and re.match(r"\w", b) or re.search(r"(https?://|www\.)\S+$", a) and re.match(r"[\w\-/%?=&.]+$", b.split()[0]) and re.search(r"[/\-_=&?.]$", a):
        return a + b
    if re.search(r"(https?://|www\.)\S{25,}$", a) and re.match(r"[\w\-%.=&?]*(/\S*|\.(html?|pdf|aspx?|php|jsp))$", b.split()[0]):
        return a + b  # a long web address cut at the end of the line
    if re.search(r"(?:^|\s)[a-z][a-z0-9-]{13,}\.$", a) and re.match(r"(?:[a-z0-9-]+\.)+(?:com|org|gov|net)\b", b.split()[0]) or re.search(r"\.(?:com|org|gov|net)/\S*[-/_]$", a) and re.match(r"[\w-]+[/.-]", b.split()[0]):
        return a + b
    return f"{a} {b}"


def paragraphs_of(segments, rules=()):
    """Lines grouped into paragraphs, items and heading candidates. Each group is a list of segments."""
    groups = []
    for s in segments:
        for g in reversed(groups[-40:]):
            if _continues(g, s, segments) and not _ruled_off(g[-1], s, rules):
                g.append(s)
                break
        else:
            groups.append([s])
    return groups


def _ruled_off(a, b, rules):
    """A line is drawn between the two, longer than the text above it (so it is no underline)."""
    return any(a["bottom"] - 0.35 * a["size"] < y < b["top"] + 0.35 * b["size"] and x0 <= a["left"] + 3 and x1 >= max(a["right"], b["right"]) - 1 and x1 - x0 > a["right"] - a["left"] + 10 for y, x0, x1 in rules)


def _continues(group, s, segments):
    last = group[-1]
    height = s["size"] * 1.2
    gap = s["top"] - last["bottom"]
    if s.get("contents") or last.get("contents") or "marker" in s or not -0.6 * height < gap < 0.55 * height or s["top"] <= last["top"] + 0.3 * height:
        return False
    if abs(s["size"] - last["size"]) > 0.8 or (s["bold"] != last["bold"] and (len(group) == 1 or s["bold"])):
        return False
    first = group[0]
    aligned = abs(s["left"] - last["left"]) <= 2.5
    hanging = "marker" in first and len(group) == 1 and first["mark_left"] - 2 <= s["left"] <= first["left"] + 3
    indented = len(group) == 1 and "marker" not in first and 0 < first["left"] - s["left"] < 40 and last["right"] > s["right"] - 60
    centered = abs((s["left"] + s["right"]) - (last["left"] + last["right"])) < 6 and s["size"] >= 9
    if not (aligned or hanging or indented or centered):
        return False
    # Line spacing: a paragraph's lines are evenly spaced, so a wider step starts a new one.
    if len(group) > 1 and s["top"] - last["top"] > 1.25 * (last["top"] - group[-2]["top"]) + 1:
        return False
    if s["bold"] and s["size"] >= last["size"]:
        return True
    # The first word would have fit on the line above, so the break was deliberate.
    column = max([o["right"] for o in segments if abs(o["left"] - s["left"]) <= 3 and abs(o["top"] - s["top"]) < 250] + [last["right"]])
    word = s["words"][0]
    fits = last["right"] + 0.3 * s["size"] + (word[2] - word[0]) < column - 12
    return not (fits and (_ENDS.search(last["text"]) or not word[4][:1].islower()) and last["right"] < column - 0.12 * (column - last["left"]))


def text_of(group):
    text = ""
    for s in group:
        text = join(text, s["text"])
    return re.sub(r"\s*(?:\.\s?){5,}", " ... ", " ".join(text.split())).strip()


def box_of(group):
    return [round(v, 1) for v in (min(s.get("mark_left", s["left"]) for s in group), min(s["top"] for s in group),
                                  max(s["right"] for s in group), max(s["bottom"] for s in group))]


def bullet_columns(blocks):
    """Bullet lists printed side by side under one heading: [[column, column, ...], ...], each column a list of items from top to bottom.

    A second column is not a sub-list: no item to its left reaches as far as its bullets. It is not the next column of an article
    either: the lists start level with each other, and nothing of its own is printed right above the second one.
    """
    boxed = [b for b in blocks if b.get("box")]
    items = sorted((b for b in boxed if b["type"] == "item" and not str(b.get("marker") or "\u2022")[:1].isalnum()), key=lambda b: b["box"][1])
    others = [b for b in boxed if b["type"] not in ("item", "figure", "watermark")]
    bands, end = [], None
    for b in items:
        cut = end is not None and any(o["box"][1] >= end - 3 and o["box"][3] <= b["box"][1] + 3 for o in others)
        if end is None or cut or b["box"][1] - end > 60:
            bands.append([])
            end = b["box"][3]
        bands[-1].append(b)
        end = max(end, b["box"][3])
    out = []
    for band in bands:
        columns = []
        for b in sorted(band, key=lambda b: b["box"][0]):
            home = next((c for c in columns if any(b["box"][0] - 60 <= o["box"][0] or o["box"][2] > b["box"][0] + 2 for o in c)), None)
            columns.append([b]) if home is None else home.append(b)
        if len(columns) < 2 or sum(len(c) >= 2 for c in columns) < 2:
            continue
        for c in columns:
            c.sort(key=lambda b: b["box"][1])
        x0, y0, x1, y1 = min(b["box"][0] for b in band), min(b["box"][1] for b in band), max(b["box"][2] for b in band), max(b["box"][3] for b in band)
        if any(o["box"][0] < x1 and o["box"][2] > x0 and o["box"][1] < y1 - 2 and o["box"][3] > y0 + 2 for o in others):
            continue
        tops = [c[0]["box"][1] for c in columns]
        if max(tops) - min(tops) > 5:
            continue
        own = False
        for c in columns[1:]:
            left, right = c[0]["box"][0], max(b["box"][2] for b in c)
            above = [o for o in others if o["box"][3] <= y0 + 3 and y0 - o["box"][3] < 40 and o["box"][0] < right and o["box"][2] > left]
            own |= any(o["box"][0] > left - 20 for o in above)
        if not own:
            out.append(columns)
    return out


def read_across(blocks):
    """Bullet columns that the blocks mix: read line by line across the columns, or a second column made a sub-list of the first."""
    at, bad = {id(b): i for i, b in enumerate(blocks)}, []
    for columns in bullet_columns(blocks):
        order = sorted((at[id(b)], k) for k, c in enumerate(columns) for b in c)
        turns = sum(a[1] != b[1] for a, b in zip(order, order[1:]))
        lowest = [min(b.get("level", 1) for b in c) for c in columns]
        if turns >= len(columns) or len(set(lowest)) > 1:
            bad.append(columns[1][0])
    return bad


def in_reading_order(blocks):
    """Reading order, with bullet lists printed side by side read one after the other."""
    whole, blocks = [], list(blocks)
    for columns in bullet_columns(blocks):
        inside = [b for c in columns for b in c]
        for k, c in enumerate(columns):
            for b in c:
                b["column"] = k
        blocks = [b for b in blocks if not any(b is o for o in inside)]
        whole.append({"type": "list", "size": inside[0]["size"], "members": inside,
                      "box": [min(b["box"][0] for b in inside), min(b["box"][1] for b in inside), max(b["box"][2] for b in inside), max(b["box"][3] for b in inside)]})
    return [o for b in _in_order(blocks + whole) for o in b.get("members", [b])]


def _in_order(blocks):
    """Columns are read one after the other; anything printed across the columns splits them into bands."""
    if len(blocks) < 2:
        return list(blocks)
    x = _gutter(blocks)
    if x is None:
        rows = []
        for b in sorted(blocks, key=lambda b: b["box"][1]):
            same = rows and b["box"][1] < rows[-1][0]["box"][1] + 0.5 * min(b["box"][3] - b["box"][1], b["size"] * 1.2)
            rows[-1].append(b) if same else rows.append([b])
        return [b for r in rows for b in sorted(r, key=lambda b: b["box"][0])]
    across = sorted((b for b in blocks if b["box"][0] < x - 1 and b["box"][2] > x + 1), key=lambda b: b["box"][1])
    rest = [b for b in blocks if b not in across]
    out = []
    for b in [*across, None]:
        band = [r for r in rest if b is None or r["box"][1] < b["box"][1]]
        rest = [r for r in rest if r not in band]
        out += _in_order([r for r in band if r["box"][2] <= x + 1]) + _in_order([r for r in band if r["box"][2] > x + 1])
        out += [b] if b else []
    return out


def _gutter(blocks):
    """The x of an empty strip between two columns of running text, or None."""
    lines = lambda bs: sum(max(1, round((b["box"][3] - b["box"][1]) / (1.25 * b["size"]))) for b in bs)  # noqa: E731
    best = None
    for x in sorted({b["box"][2] + 1 for b in blocks}):
        left = [b for b in blocks if b["box"][2] <= x]
        right = [b for b in blocks if b["box"][0] >= x]
        if not left or not right:
            continue
        low, high = max(min(b["box"][1] for b in left), min(b["box"][1] for b in right)), min(max(b["box"][3] for b in left), max(b["box"][3] for b in right))
        near = lambda bs: [b for b in bs if b["box"][3] > low and b["box"][1] < high]  # noqa: E731
        a, c = lines(near(left)), lines(near(right))
        across = lines([b for b in blocks if b["box"][0] < x < b["box"][2]])
        if min(a, c) < 4 or across > 0.5 * lines(blocks):
            continue
        # Labels beside their text are short and level with it: those are rows, not columns.
        single = [b for b in near(left) if b["box"][3] - b["box"][1] < 2.6 * b["size"]]
        level = sum(any(abs(b["box"][1] - o["box"][1]) < 3 for o in right) for b in single)
        if len(near(left)) >= 2 and level > 0.6 * len(near(left)):
            continue
        score = min(a, c) - 1.5 * across
        if best is None or score > best[0]:
            best = (score, x)
    return best[1] if best else None
