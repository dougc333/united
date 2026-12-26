"""The state machine: reads a document's HTML pages in order and cuts them into chunks that keep their place and conditions.

State:   path   the headings above this text, outermost first
         lead   the sentence that introduces the current list ("We will not pay for:") and the outer items around this one
         chunk  the text collected so far
Moves:   heading    -> close the chunk; drop headings of the same or lower rank; add this one
         paragraph  -> join to the last one if a page break cut it in two; otherwise add
         item       -> add; remember outer items, so a chunk that starts mid-list repeats what the list is about
         table      -> close the chunk; the table is its own chunk, each row written with its column headings
         footer, watermark, contents page -> no change

The chunk rules are from geha/table_reviewer/server/brochure_chunks.py, made general: no wording of one brochure is built in.
"""
import json
import re
from collections import Counter

from lxml import html as lxml_html

LONGEST = 1800
_PART = re.compile(r"^(part|section|article|chapter|schedule|appendix|parte|secci[oó]n|cap[ií]tulo)\s+([\dIVXLC]+|[A-Z])\b", re.I)
_CONTINUED = re.compile(r"\s*\((?:cont(?:inued|\.|’d|'d)?|continuaci[oó]n)\)\s*$", re.I)
_OPEN = re.compile(r"[.!?:;。！？：…]['\")\u201d\u2019]*$")


def elements(page_html):
    """[{kind, text, level, size, id, box, marker, rows}] in reading order."""
    out = []
    tree = lxml_html.fromstring(page_html)
    for e in tree.xpath("//article//*[self::h1 or self::h2 or self::h3 or self::p or self::li or self::table or self::footer or self::aside]"):
        text = " ".join("".join(t for t in e.itertext()).split())
        item = {"id": e.get("id"), "box": [float(v) for v in e.get("data-box").split(",")] if e.get("data-box") else None, "size": float(e.get("data-size") or 0), "text": text}
        if e.tag in ("h1", "h2", "h3"):
            item.update(kind="heading", level=int(e.tag[1]))
        elif e.tag == "li":
            m = "".join(e.xpath("./span[@class='m']/text()"))
            item.update(kind="item", marker=m, text=text[len(m):].strip(), level=len(e.xpath("ancestor::ul")))
        elif e.tag == "table":
            item.update(kind="table", rows=_grid(e))
        else:
            item["kind"] = {"p": "paragraph", "footer": "footer", "aside": "watermark"}[e.tag]
        out.append(item)
    return out


def _grid(table):
    """Every row at full width. A merged cell's text is repeated in each place it covers."""
    grid = {}
    for i, r in enumerate(table.xpath(".//tr")):
        j = 0
        for c in r.xpath("./td|./th"):
            while (i, j) in grid:
                j += 1
            for br in c.iter("br"):  # one item a line: keep the items apart
                br.tail = "; " + (br.tail or "")
            text = " ".join("".join(c.itertext()).split())
            for a in range(int(c.get("rowspan") or 1)):
                for b in range(int(c.get("colspan") or 1)):
                    grid[i + a, j + b] = text
    tall, wide = 1 + max((i for i, _ in grid), default=0), 1 + max((j for _, j in grid), default=0)
    return [[grid.get((i, j), "") for j in range(wide)] for i in range(tall)]


def _row_text(head, row):
    """'Heading: cell; Heading: cell'. A merged cell is written once, with the headings it covers."""
    out = []
    for h, c in zip(head, row):
        if c and out and out[-1][1] == c:
            out[-1][0] += [h] if h and h not in out[-1][0] else []
        elif c:
            out.append([[h] if h else [], c])
    return "; ".join(f"{' / '.join(h)}: {c}" if h else c for h, c in out)


def _is_contents(items):
    lines = [i["text"] for i in items if i["kind"] in ("paragraph", "item", "heading")]
    dotted = sum(bool(re.search(r"(\.\s?){5,}|…{2,}", t)) for t in lines)
    numbered = sum(bool(re.search(r"\D\s?\d{1,3}$", t)) and len(t) < 120 for t in lines)
    return len(lines) >= 5 and (dotted >= 0.4 * len(lines) or numbered >= 0.7 * len(lines))


def chunks(pages, document, languages=None):
    """pages: {page number: html}. Returns the chunks of one document."""
    read = {n: elements(h) for n, h in sorted(pages.items())}
    sizes = Counter(round(i["size"]) for items in read.values() for i in items if i["kind"] == "heading" and i["size"])
    order = sorted(sizes, reverse=True)
    out, path, lead, outer, chunk = [], [], "", {}, None
    empty_heading = False

    def rank(i):
        base = order.index(round(i["size"])) + 1 if i["size"] else min(i["level"], len(order) or 3)
        return 0.5 if _PART.match(i["text"]) else base

    def close():
        nonlocal chunk
        if chunk and chunk["parts"]:
            chunk["text"] = "\n".join(chunk.pop("parts"))
            out.append(chunk)
        chunk = None

    def add(text, page, i, starts_with=""):
        nonlocal chunk
        if chunk and sum(map(len, chunk["parts"])) + len(text) > LONGEST:
            close()
        if chunk is None:
            chunk = {"kind": "text", "path": [t for _, t in path], "pages": [], "boxes": [], "parts": []}
            if starts_with:
                chunk["lead"] = starts_with
        chunk["parts"].append(text)
        if page not in chunk["pages"]:
            chunk["pages"].append(page)
        chunk["boxes"].append([page, i["id"], i["box"]])

    last = None  # the last paragraph or item, for joining across a page break
    for n, items in read.items():
        if _is_contents(items):
            continue
        first = True
        for i in items:
            if i["kind"] in ("footer", "watermark") or i["kind"] != "table" and not i["text"]:
                continue
            if i["kind"] == "heading":
                text, r = _CONTINUED.sub("", i["text"]), rank(i)
                last, first = None, False
                if path and path[-1][1] == text:
                    continue  # the same heading printed again on the next page
                close()
                if empty_heading and path and path[-1][0] == r and len(path[-1][1]) + len(text) < 160:
                    path[-1] = (r, f"{path[-1][1]} {text}")  # one heading set on two lines
                else:
                    path = [p for p in path if p[0] < r] + [(r, text)]
                lead, outer, empty_heading = "", {}, True
                continue
            empty_heading = False
            if i["kind"] == "table":
                close()
                last, first = None, False
                head, rows = i["rows"][0], i["rows"][1:]
                lines = [_row_text(head, r) for r in rows]
                out.append({"kind": "table", "path": [t for _, t in path], "pages": [n], "boxes": [[n, i["id"], i["box"]]], "rows": i["rows"], "text": "\n".join(filter(None, lines)), **({"lead": lead} if lead else {})})
                continue
            cut = first and last and last["page"] != n and chunk and i["kind"] == "paragraph" and not _OPEN.search(last["text"]) and re.match(r"[a-zà-ÿа-я(,;]|\d", i["text"])
            first = False
            if cut:
                chunk["parts"][-1] += (" " if not chunk["parts"][-1].endswith("-") else "") + i["text"]
                chunk["pages"] += [n] if n not in chunk["pages"] else []
                chunk["boxes"].append([n, i["id"], i["box"]])
                last = {"text": i["text"], "page": n}
                continue
            if i["kind"] == "item":
                level = i["level"]
                outer = {k: v for k, v in outer.items() if k < level}
                around = " > ".join([lead, *outer.values()] if lead else outer.values())
                line = f"{'  ' * (level - 1)}{i['marker'] if re.search(r'[^\W_]', i['marker']) else '-'} {i['text']}"
                add(line, n, i, around)
                outer[level] = i["text"][:200]
            else:
                outer = {}
                lead = i["text"][-400:] if i["text"].rstrip().endswith((":", "：")) else ""
                for part in _sentences(i["text"]):
                    add(part, n, i)
            last = {"text": i["text"], "page": n}
    close()
    for k, c in enumerate(out, 1):
        c["chunk_id"], c["document"] = f"{k:04d}", document
        c["language"] = Counter((languages or {}).get(p, "en") for p in c["pages"]).most_common(1)[0][0]
    return out


def _sentences(text):
    """A paragraph longer than a chunk is cut between sentences."""
    if len(text) <= LONGEST:
        return [text]
    parts = [""]
    for s in re.split(r"(?<=[.!?;。！？])\s*(?=\S)", text) if not re.search(r"[a-z]", text) else re.split(r"(?<=[.!?;])\s+", text):
        if parts[-1] and len(parts[-1]) + len(s) > LONGEST:
            parts.append("")
        parts[-1] = f"{parts[-1]} {s}".strip()
    return parts


def write(pages, document, path, languages=None):
    found = chunks(pages, document, languages)
    path.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in found), encoding="utf-8")
    return len(found)
