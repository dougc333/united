"""Pages for a person to read: runs/table-review.md (counts and every table that is not right) and runs/table-review.html (the same tables, PDF beside ours). No AI calls."""
import base64
import html
import io
import json
from collections import Counter

from PIL import Image

from config import OUT
from page_html import LEFT, UP

RUNS = OUT.parent / "runs"
SAY = {"wrong": "Wrong rows, columns, headings or merged cells", "missed": "Tables left as plain text", "paired lists": "Separate lists printed side by side, paired up row by row",
       "unsure": "Could not be decided"}


def picture(folder, box):
    im = Image.open(folder / "source.png").convert("RGB")
    k = 110 / 72
    if box:
        im = im.crop((max(0, int(box[0] * k - 15)), max(0, int(box[1] * k - 40)), min(im.width, int(box[2] * k + 15)), min(im.height, int(box[3] * k + 20))))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=70)
    return base64.b64encode(b.getvalue()).decode()


def grid(rows):
    out = []
    for r, row in enumerate(rows):
        cells = ""
        for c, x in enumerate(row):
            if x in (LEFT, UP):
                continue
            w, h = 1, 1
            while c + w < len(row) and row[c + w] == LEFT:
                w += 1
            while r + h < len(rows) and c < len(rows[r + h]) and rows[r + h][c] == UP:
                h += 1
            cells += f"<td colspan={w} rowspan={h}>{html.escape(x)}</td>"
        out.append(f"<tr>{cells}</tr>")
    return "<table>" + "".join(out) + "</table>"


def main():
    res = [json.loads(l) for l in open(OUT / "table_review.jsonl")]
    all_ = [(r, t) for r in res for t in r["tables"]]
    c = Counter(t["verdict"] for _, t in all_)
    n = sum(c.values()) - c["not a table"]
    good = c["correct"] + c["list"]
    md = [f"# Table review of the finished text documents", "",
          f"{n:,} tables on {len({(r['document'], r['page']) for r, _ in all_}):,} pages. {good:,} ({good / n:.1%}) keep the structure the PDF has.", "",
          "| Verdict | Tables | Meaning |", "|---|---|---|",
          f"| correct | {c['correct']:,} | every word stands in the row and column where the PDF prints it |",
          f"| list | {c['list']} | one column or one row: nothing to mix up |",
          f"| paired lists | {c['paired lists']} | {SAY['paired lists'].lower()}: each column is right, but one row does not belong together |",
          f"| wrong | {c['wrong']} | rows, columns, headings or merged cells differ |",
          f"| missed | {c['missed']} | the PDF has a table, the page has it as plain text |",
          f"| unsure | {c['unsure']} | could not be decided |", ""]
    page = ["<!doctype html><meta charset=utf-8><title>Table review</title><style>body{font:14px system-ui;margin:24px;color:#222}h3{margin:28px 0 4px}.p{display:flex;gap:16px;align-items:flex-start}.p>*{flex:1;min-width:0}img{max-width:100%;border:1px solid #bbb}table{border-collapse:collapse;font-size:12px}td{border:1px solid #999;padding:3px;vertical-align:top}.n{color:#a00}</style>",
            f"<h1>Tables that are not right</h1><p>{n - good} of {n:,}. Left: the PDF. Right: our table.</p>"]
    for v, title in SAY.items():
        if not c[v]:
            continue
        md += [f"## {title}", ""]
        page.append(f"<h2>{title} ({c[v]})</h2>")
        for r, t in all_:
            if t["verdict"] != v:
                continue
            folder = OUT / r["document"] / f"page-{r['page']:03d}"
            why = t.get("note") or (t["why"][0] if t["why"] else "")
            md.append(f"- {r['document']}, page {r['page']}: {why or SAY[v].lower()}")
            ours = next((b["rows"] for b in json.loads((folder / "blocks.json").read_text()) if b["id"] == t["id"]), None) if t["id"] else None
            page.append(f"<h3>{html.escape(r['document'])}, page {r['page']}</h3><p class=n>{html.escape(why)}</p><div class=p><img src='data:image/jpeg;base64,{picture(folder, t['box'])}'><div>{grid(ours) if ours else '<p>No table here: the words are in the page as text.</p>'}</div></div>")
        md.append("")
    marks = [(r, t) for r, t in all_ if t.get("merged_not_marked") and t["verdict"] == "correct"]
    md += ["## Small: merged cells without a mark", "", f"In {len(marks)} tables counted as correct, a cell that the PDF draws over several columns stands in its first column with empty cells after it.", ""]
    md += [f"- {r['document']}, page {r['page']}: {', '.join(t['merged_not_marked'][:4])}" for r, t in marks]
    fixed = [(r, t) for r, t in all_ if (t.get("note") or "").startswith("repaired by code")]
    md += ["", "## Repaired by code", "", f"{len(fixed)} tables were repaired after the first review (`src/fix_tables.py`): lists printed side by side now stand one list to a cell, or one after the other, and tables left as text were built from the grid the PDF draws. Each was looked at beside its PDF. The pages as they were are in `before-table-fix/` in each page's folder under `out/`.", ""]
    md += [f"- {r['document']}, page {r['page']}" for r, t in fixed]
    md += ["", "## How it was checked", "",
           "Code finds each word of a table in the PDF, works out the rows and columns that fit those places best, and reports words that stand elsewhere, cells cut by drawn lines, words left out, and drawn tables that are missing. It uses no AI.", "",
           "Every table the code marked wrong, unsure or missed was then looked at beside its PDF, and that verdict counts (`planning/looked_at.tsv`). Most of the first flags were false alarms.", "",
           "To test the \"correct\" verdict, 80 of those tables were looked at too: 40 picked at random and 40 with three or more columns. No value stood in a wrong row or column. Two were incomplete (blank form rows left out, first rows left as text) and are now counted as wrong, so expect about 2 or 3 in 100 of the unviewed \"correct\" ones to have a gap like that. The repair also turned up 3 more joined drug lists that the code had called correct, because their lines happened to stand level; those are repaired too. For long tables the look covered the top part and the code covered the rest."]
    (RUNS / "table-review.md").write_text("\n".join(md) + "\n")
    (RUNS / "table-review.html").write_text("\n".join(page))
    print(c, n, good)


if __name__ == "__main__":
    main()
