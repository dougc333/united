"""Tables that run over several pages, put back together. No AI.

    join(pages)    pages: {page number: blocks}. Returns [{"pages", "head", "rows", "source", "joined", "doubtful"}], one entry per table of the document
    check(...)     every row of every page is in the result exactly once, a repeated heading row or a row cut by the page break excepted
    python join_tables.py [out_batch2]     writes long_tables.json beside each document's pages and prints a count

The table at the foot of one page and the table at the top of the next are one table when they have the same number of columns, stand at the
same left and right edge, and either the heading rows are printed again or the second one has no heading row of its own.
A row is joined with the last row of the page before only when it can't stand alone: its first cell is empty or marked as merged with the row
above, and the text above stops in the middle. When that can't be told, the row stays by itself and is listed under "doubtful".
A row whose first cell is empty gets the mark "merged with the one above" unless the table leaves labels empty elsewhere on that page ("carried").
"source" gives for every row the pages and row numbers it came from.
"""
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from page_html import LEFT, UP

_MORE = re.compile(r"\((?:cont(?:inued|\.|’d|'d)?|continuaci[oó]n)\)|^(?:continued|continuaci[oó]n)\b", re.I)
_ENDS = re.compile(r"[.!?:;)\]%®™*†\d]['\"”’]*$")
_norm = lambda c: re.sub(r"\W+", " ", _MORE.sub("", c)).strip().casefold()  # noqa: E731
_same_row = lambda a, b: len(a) == len(b) and any(map(_norm, a)) and all(_norm(x) == _norm(y) for x, y in zip(a, b))  # noqa: E731
_real = lambda c: c not in ("", LEFT, UP)  # noqa: E731
_words = lambda rows: Counter(w for r in rows for c in r if _real(c) for w in re.findall(r"\w+", c.casefold()))  # noqa: E731


def _edges(blocks):
    """(last table if nothing but footers follows, first table if nothing but footers and headings that say 'continued' come before)."""
    solid = [b for b in blocks if b["type"] not in ("footer", "figure", "watermark") and (b["type"] == "table" or (b.get("text") or "").strip())]
    first = next((b for b in solid if not (b["type"] == "heading" and _MORE.search(b["text"]))), None)
    last = solid[-1] if solid else None
    return last if last and last["type"] == "table" else None, first if first and first["type"] == "table" else None


def _near(a, b):
    """Same left and right edge. Pages read by an LLM may have no box: then the columns and headings decide alone."""
    if not a.get("box") or not b.get("box"):
        return None
    return abs(a["box"][0] - b["box"][0]) < 9 and abs(a["box"][2] - b["box"][2]) < 9


def _heading(row, below):
    """A row that names columns: short, no amounts, at least two cells, all filled."""
    cells = [c for c in row if c not in (LEFT, UP)]
    return len(cells) >= 2 and all(cells) and all(len(c) < 60 and not re.search(r"[$%]|\d{3}", c) and not c.rstrip().endswith((".", ",", ";")) and c[:1].upper() == c[:1] for c in cells) \
        and any(len(" ".join(r)) > 1.5 * len(" ".join(row)) for r in below[:4])


def _cut(above, row):
    """'yes' if row goes on with the text of the row above, 'maybe' if that can't be told, else 'no'."""
    if not any(map(_real, row)) or _real(row[0]):
        return "no"
    going = [(a, c) for a, c in zip(above, row) if _real(c)]
    if going and all(_real(a) and re.match(r"[a-zà-ÿ(,;]", c) for a, c in going) and any(not _ENDS.search(a.strip()) for a, _ in going):
        return "yes"
    return "maybe"


def join(pages):
    out, open_table, last_page = [], None, None
    for n in sorted(pages):
        blocks = pages[n]
        at_end, at_start = _edges(blocks)
        for b in blocks:
            if b["type"] != "table" or not b.get("rows"):
                continue
            wide = max(map(len, b["rows"]))
            rows = [list(r) + [""] * (wide - len(r)) for r in b["rows"]]
            t = open_table
            goes_on = t and b is at_start and last_page == n - 1 and t["wide"] == wide and _near(t["block"], b) is not False
            repeated = 0
            if goes_on:
                for skip in range(min(3, len(t["rows"]))):  # the first page may have a title row above the heading row that is repeated
                    k = 0
                    while k < min(4, len(rows), len(t["rows"]) - skip) and _same_row(rows[k], t["rows"][skip + k]):
                        k += 1
                    repeated = max(repeated, k)
                own = _heading(rows[repeated], rows[repeated + 1:]) if repeated < len(rows) else False
                # without a repeated heading: only with equal edges, and only if this one doesn't start with headings of its own
                goes_on = repeated > 0 or not own and _near(t["block"], b) is True and wide > 1 and any(rows[0])
            if not goes_on:
                t = {"pages": [], "rows": [], "head": rows[:1], "source": [], "dropped": [], "joined": [], "doubtful": [], "carried": [], "wide": wide}
                out.append(t)
                repeated = 0
            t["dropped"] += [[n, b["id"], k] for k in range(repeated)]
            fresh = goes_on
            for k in range(repeated, len(rows)):
                row = rows[k]
                how = _cut(t["rows"][-1], row) if fresh and t["rows"] else "no"
                if how == "yes":
                    t["rows"][-1] = [f"{a} {c}".strip() if _real(c) and _real(a) else c if _real(c) else a for a, c in zip(t["rows"][-1], row)]
                    t["source"][-1].append([n, b["id"], k])
                    t["joined"].append([n, b["id"], k])
                else:
                    if how == "maybe" and row[0] == "" and t["rows"][-1][0] != "" and len(t["rows"]) > len(t["head"]) and not any(r[0] == "" and any(map(_real, r)) for r in rows[k + 1:]):
                        row = [UP, *row[1:]]  # a group's label is printed once; the group goes on over the page break
                        t["carried"].append([n, b["id"], k])
                    elif how == "maybe":
                        t["doubtful"].append([n, b["id"], k])
                    t["rows"].append(row)
                    t["source"].append([[n, b["id"], k]])
                fresh = False
            t["pages"].append(n)
            t["block"] = b
            open_table = t if b is at_end else None
        if at_end is None:
            open_table = None
        last_page = n
    return out


def check(pages, found):
    """[] if no row was lost or doubled and every word is still there."""
    wrong = []
    given = {(n, b["id"], k): r for n, bs in pages.items() for b in bs if b["type"] == "table" for k, r in enumerate(b.get("rows") or [])}
    used = Counter(tuple(s) for t in found for src in t["source"] for s in src)
    dropped = Counter(tuple(s) for t in found for s in t["dropped"])
    wrong += [f"lost: page {k[0]}, {k[1]}, row {k[2] + 1}" for k in given if not used[k] and not dropped[k]]
    wrong += [f"doubled: page {k[0]}, {k[1]}, row {k[2] + 1}" for k in given if used[k] + dropped[k] > 1]
    before = _words([r for k, r in given.items() if not dropped[k]])
    after = _words([r for t in found for r in t["rows"]])
    if before != after:
        wrong.append(f"words differ: {list(((before - after) + (after - before)).items())[:6]}")
    for t in found:
        for s in t["dropped"]:
            if not any(_same_row(given[tuple(s)], r) for r in t["rows"][:7]):
                wrong.append(f"dropped a row that is no heading: page {s[0]}, row {s[2] + 1}")
        last = [s[0] for src in t["source"] for s in src]
        if last != sorted(last):
            wrong.append("rows out of page order")
    return wrong


def mend(pages):
    """The same pages with rows cut by a page break made whole, on the page where they begin, and labels carried over. For the policy rules."""
    found = join(pages)
    if check(pages, found):
        return pages
    new = {n: [{**b, "rows": [list(r) for r in b["rows"]]} if b["type"] == "table" else b for b in bs] for n, bs in pages.items()}
    at = {(n, b["id"]): b for n, bs in new.items() for b in bs if b["type"] == "table"}
    gone = Counter()
    for t in found:
        for row, src in zip(t["rows"], t["source"]):
            n, i, k = src[0]
            wide = len(at[n, i]["rows"][k])
            at[n, i]["rows"][k] = row[:wide]
            for m, j, q in src[1:]:
                at[m, j]["rows"][q] = None
                gone[m, j] += 1
    for key in gone:
        b = at[key]
        if len(b.get("indent") or []) == len(b["rows"]):
            b["indent"] = [x for x, r in zip(b["indent"], b["rows"]) if r is not None]
        b["rows"] = [r for r in b["rows"] if r is not None]
    return {n: [b for b in bs if b["type"] != "table" or b["rows"]] for n, bs in new.items()}


def document(folder):
    pages = {int(f.parent.name[5:]): json.loads(f.read_text()) for f in sorted(Path(folder).glob("page-*/blocks.json"))}
    found = join(pages)
    wrong = check(pages, found)
    for t in found:
        t.pop("block"), t.pop("wide")
    long = [t for t in found if len(t["pages"]) > 1]
    if long and not wrong:
        (Path(folder) / "long_tables.json").write_text(json.dumps(long, ensure_ascii=False), encoding="utf-8")
    return Path(folder).name, len(found), [(t["pages"], len(t["rows"]), len(t["dropped"]), len(t["joined"]), len(t["doubtful"])) for t in long], wrong


if __name__ == "__main__":
    from config import HOME
    folders = [f for f in sorted((HOME / (sys.argv[1] if len(sys.argv) > 1 else "out_batch2")).iterdir()) if f.is_dir() and any(f.glob("page-*"))]
    total, documents, bad, longest = Counter(), 0, [], []
    with ProcessPoolExecutor(6) as pool:
        for name, n, long, wrong in pool.map(document, folders, chunksize=4):
            total.update(tables=n, long=len(long), pages=sum(len(t[0]) for t in long), dropped=sum(t[2] for t in long), joined=sum(t[3] for t in long), doubtful=sum(t[4] for t in long))
            documents += bool(long)
            bad += [(name, w) for w in wrong[:3]]
            longest += [(len(t[0]), name, t[0][0], t[1]) for t in long]
    print(dict(total), "in", documents, "documents; failed checks:", len(bad), bad[:5])
    print(sorted(longest, reverse=True)[:8])
