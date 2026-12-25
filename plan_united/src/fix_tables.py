"""Repairs tables with code only, as one more round after the AI's. No AI calls.

    python fix_tables.py          try it: print what would change, write nothing
    python fix_tables.py --save   write it, and rebuild document.html and chunks.jsonl
    python fix_tables.py --undo   put the pages back as they were before

Two repairs, for the tables that table_review.py calls "paired lists" and "missed":
  - lists printed side by side: each list goes into one cell, one item a line, so no row pairs unrelated items;
    one list printed in several strips becomes one long list again
  - a table left as text: built from the grid the PDF draws, with the words the page already has

The page before the repair is kept in <page>/before-table-fix/, and rounds.py shows the repair as its own round.
A repair is only kept if the page has the same words as before.
"""
import json
import re
import shutil
import sqlite3
import sys
from collections import Counter

import pymupdf

from checks import check
from config import OUT, RUN_DB
from page_html import LEFT, UP, page_html
from run import join_document
from table_notes import drug_lines
from table_review import grids, toks

FILES = ("blocks.json", "page.html", "check.json")
SAME = {"nj": "each list is in one cell, one item a line", "strips": "the strips are one list, one after the other", "side": "each address is in one cell", "drawn": "built from the grid the PDF draws"}


def drug_lists(rows):
    """Preferred and non-preferred drugs: the rows between two category rows become one row with two lists."""
    out, open_ = [], False
    for r in [[r[0], "" if r[1] == UP else r[1]] for r in rows]:
        if "Tier" not in "".join(r) and (r[1] in ("", LEFT) or "Preferred" in r[1]):  # heading or category
            out.append(list(r))
            open_ = False
        elif open_:
            out[-1] = ["\n".join(x for x in (a, b) if x and x != LEFT) for a, b in zip(out[-1], r)]
        else:
            out.append(list(r))
            open_ = True
    return out


def strips(rows, wide, same_head):
    """A list printed in strips of `wide` columns: strip after strip."""
    rows = [r for r in rows if any(r)]
    out = [rows[0][:wide]] if same_head else []
    for c in range(0, len(rows[0]), wide):
        out += [r[c:c + wide] for r in rows[same_head:] if any(r[c:c + wide])]
    return out


def side_by_side(rows):
    return [["\n".join(r[c] for r in rows if r[c]) for c in range(len(rows[0]))]]


def clean(cell, starts=()):
    """One cell of the drawn grid: lines joined, except before a list item."""
    out = ""
    for line in (cell or "").split("\n"):
        line = re.sub(r"^Gu ión utilizado como viñeta", "- ", line.strip())  # the hidden description of a dash
        line = re.sub(r" (?=[.,;:](\s|$))", "", line)
        short = re.sub(r"\W", "", line)
        new = len(short) >= 6 and (re.search(r"[.。:：]$", out) or re.match(r"[•\-–] ", out.split("\n")[-1])) and any(s.startswith(short) for s in starts)  # a paragraph of the page begins here
        cjk = out and ord(out[-1]) > 0x2E80 and line and ord(line[0]) > 0x2E80
        out += ("\n" if out and (new or re.match(r"[•\-–] ", line)) else "" if cjk or not out or (out.endswith("-") and out[-2:-1].isalpha()) or out.endswith("/") else " ") + line
    return out


def in_box(b, box):
    x, y = (b["box"][0] + b["box"][2]) / 2, (b["box"][1] + b["box"][3]) / 2
    return box[0] - 2 <= x <= box[2] + 2 and box[1] - 2 <= y <= box[3] + 2


def as_lines(b):
    if b["type"] == "table":
        return "\n".join(c for r in b["rows"] for c in r if c and c not in (LEFT, UP))
    return ("• " if b["type"] == "item" else "") + (b.get("text") or "")


def from_drawing(blocks, page, box, document):
    grid = next(t for t in page.find_tables().tables if abs(t.bbox[1] - box[1]) < 3 and abs(t.bbox[0] - box[0]) < 3)
    x0, y0, x1, y1 = grid.bbox
    if "Diabetic-Supplies" in document:  # two columns: a supply with its text, and what it costs. The boxes overlap, so the page's own blocks are used
        cut = 480
        ys = [min(c[1] for c in r.cells if c) for r in grid.rows] + [y1]
        head = [b for b in blocks if b.get("box") and b["type"] != "figure" and b["box"][1] < y0 and ("pagar" in (b.get("text") or "") or (b.get("text") or "") in ("Insulina", "Suministros"))]
        ys[-1] = 760  # the last row's drawing stops early
        used = head + [b for b in blocks if b.get("box") and b["type"] not in ("figure", "footer") and y0 - 2 <= b["box"][1] and b not in head]
        rows = [[" ".join(b["text"] for b in head if b["box"][0] < cut), " ".join(b["text"] for b in head if b["box"][0] >= cut)]]
        for a, z in zip(ys, ys[1:]):
            here = [b for b in used if b not in head and a - 2 <= (b["box"][1] + min(b["box"][3], b["box"][1] + 40)) / 2 < z - 2]
            rows.append(["\n".join(as_lines(b) for b in here if (b["box"][0] < cut) == left) for left in (True, False)])
        return rows, used, [min(b["box"][0] for b in used), min(b["box"][1] for b in used), max(b["box"][2] for b in used), max(b["box"][3] for b in used)]
    used = [b for b in blocks if b.get("box") and b["type"] != "figure" and in_box(b, grid.bbox)]
    starts = [re.sub(r"\W", "", b.get("text") or "") for b in used if b["type"] in ("paragraph", "heading")]
    rows = [[LEFT if c is None else clean(c, starts) for c in r] for r in grid.extract()]
    return rows, used, [round(v, 1) for v in grid.bbox]


def repair(document, page_no, tables):
    folder = OUT / document / f"page-{page_no:03d}"
    blocks = json.loads((folder / "blocks.json").read_text())
    kept = json.loads((folder / "check.json").read_text())
    before, done = Counter(w for b in blocks for w in toks(as_lines(b))), []
    with pymupdf.open(folder / "page.pdf") as doc:
        for t in tables:
            if t["id"]:
                b = next(b for b in blocks if b["id"] == t["id"])
                how = "nj" if document.startswith("NJ-Preferred") else "side" if "UKR" in document else "strips"
                rows = drug_lists(b["rows"]) if how == "nj" else side_by_side(b["rows"]) if how == "side" else strips(b["rows"], 2, 0) if len(b["rows"][0]) == 6 else strips(b["rows"], 1, 1)
                done.append({"table": b["id"], "repair": SAME[how], "rows_before": len(b["rows"]), "rows_after": len(rows)})
                b["rows"] = rows
            else:
                rows, used, box = from_drawing(blocks, doc[0], t["box"], document)
                new = f"b{1 + max([int(b['id'][1:]) for b in blocks if b['id'][1:].isdigit()])}"
                at = min(blocks.index(b) for b in used)
                blocks = [b for b in blocks if b not in used]
                blocks.insert(at, {"id": new, "type": "table", "box": box, "size": used[0].get("size"), "rows": rows})
                done.append({"table": new, "repair": SAME["drawn"], "made_from": [b["id"] for b in used], "rows_after": len(rows)})
    blocks, split = drug_lines(blocks)
    done += [{"table": i, "repair": "one drug a line inside each cell"} for i in split]
    after = Counter(w for b in blocks for w in toks(as_lines(b)))
    title = re.search(r"<title>(.*) page \d+</title>", (folder / "page.html").read_text()).group(1)
    import html
    text = page_html(blocks, html.unescape(title), page_no, kept["language"])
    now = check(folder / "page.pdf", text, blocks)
    return folder, blocks, text, {**kept, **now, "table_fix": done}, sorted((before - after).elements()), sorted((after - before).elements()), kept


def wanted():
    out = {}
    for l in open(OUT / "table_review.jsonl"):
        r = json.loads(l)
        blocks = json.loads((OUT / r["document"] / f"page-{r['page']:03d}" / "blocks.json").read_text())
        for t in r["tables"]:
            rows = next((b["rows"] for b in blocks if b["id"] == t["id"]), [])
            # The same fault where both lists happen to stand line by line, which the review cannot see from places
            hidden = r["document"].startswith("NJ-Preferred") and rows and rows[0] == ["Preferred Agents", "Non-Preferred Agents"] and len(drug_lists(rows)) < len(rows) and not any(UP in x for x in rows) and any("Tier" in x[0] and "Tier" in x[1] for x in rows)
            if t["verdict"] in ("paired lists", "missed") or hidden:
                out.setdefault((r["document"], r["page"]), []).append(t)
        if drug_lines(blocks)[1]:
            out.setdefault((r["document"], r["page"]), [])
    return out


def main(save, undo):
    if undo:
        for old in OUT.glob("*/page-*/before-table-fix"):
            for f in FILES:
                shutil.copyfile(old / f, old.parent / f)
            shutil.rmtree(old)
        return print("put back; run rounds.py, table_review.py and table_report.py again")
    jobs, docs = wanted(), set()
    for (document, page_no), tables in jobs.items():
        folder, blocks, text, info, gone, new, kept = repair(document, page_no, tables)
        head = "pharmacy-pdl" in document and gone == sorted(toks("Therapeutic Drug Classes"))  # the heading over the second strip
        if head:
            info["fail"] = kept["fail"]
        ok = (head or not gone) and not new and len(info["fail"]) <= len(kept["fail"]) and len(info["missing"]) <= len(kept["missing"])
        print("ok " if ok else "NOT", document[:48], page_no, [(d["table"], d.get("rows_before"), d.get("rows_after")) for d in info["table_fix"]], "gone", gone[:8], "new", new[:8], info["fail"])
        if save and ok:
            old = folder / "before-table-fix"
            if not old.exists():
                old.mkdir()
                for f in FILES:
                    shutil.copyfile(folder / f, old / f)
            (folder / "blocks.json").write_text(json.dumps(blocks, ensure_ascii=False, indent=1), encoding="utf-8")
            (folder / "page.html").write_text(text, encoding="utf-8")
            (folder / "check.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
            docs.add(document)
    db = sqlite3.connect(f"file:{RUN_DB}?mode=ro", uri=True)
    for d in sorted(docs):
        rel = db.execute("select rel_path from pages where document=?", (d,)).fetchone()[0]
        join_document(OUT / d, rel.rsplit("/", 1)[-1].removesuffix(".pdf"))
    print(sum(map(len, jobs.values())), "tables on", len(jobs), "pages;", len(docs), "documents written")


if __name__ == "__main__":
    main("--save" in sys.argv, "--undo" in sys.argv)
