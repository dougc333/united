"""correct_tables.md: the 20 training answers that the person checked and marked correct. No model.   /Users/dc/geha/.venv/bin/python correct_tables.py"""
import html, json, random, re, shutil, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / "colab")); sys.argv = ["x"]
import task
src = (HERE / "twenty.py").read_text(); ns = {"html": html, "LEFT": "<<", "UP": "^^"}; exec(src[src.index("def table(rows):"):src.index("picks = ")], ns)
picks = random.Random(20).sample(json.loads((HERE / "exp1.json").read_text())["train_tables"], 20)
top = """# Correct tables: 20 checked training answers

dc looked at all 20 pages beside their PDF pages and marked every one as correct on 25 December 2026.

> This is the same comparison of Docling and PyMuPDF as before. There, it showed which pages were hard, because the two disagreed. Here it works the other way around: where they agree, the table can be trusted as a training answer.

## Which software made these tables

No AI language model wrote them. Each table was read twice:

1. **PyMuPDF 1.28.2 and our own code.** PyMuPDF gives the words stored in the PDF and the lines drawn on the page. For a table with a full grid, its table finder (`find_tables`, drawn lines only) gives the cells. For a table with lines between the rows only, our own code finds the columns from where the text starts. The table below is this one.
2. **Docling%s**, run on Colab in December 2026 with text recognition from pictures (OCR) off, installed from the GitHub copy `dougc333/docling`. The exact version wasn't saved with the output; this repository's own requirements name 2.126.0. It finds rows and columns with its own layout and table models, which are neural networks but not language models. It didn't use the first reader's result.

**When they count as the same:** at least 97%% of the cells hold the same text, spaces and punctuation aside. The rule compares what is in the cells, not each cell's position. Before that comparison, the words in Docling's cells are put in the order PyMuPDF gives them. On these 20 pages all cells had the same text.

"""
version = ""
out = [top % version]
for n, (doc, page, rel, _) in enumerate(picks, 1):
    raw = json.loads(Path(f"/Users/dc/plan_united/out_batch2/{doc}/page-{page:03d}/blocks.json").read_text()); T = [b for b in raw if b["type"] == "table"]
    shutil.copyfile(HERE / f"check20/{n:02d}.jpg", HERE / f"correct_tables/{n:02d}.jpg")
    how = {"drawn": "full grid, `find_tables`", "ruled": "lines between the rows, our own code"}
    out.append(f"## {n}. {Path(rel).stem}, page {page}\n\n- **Document:** `{rel}`\n- **Checked:** correct, dc, 25 December 2026\n- **Read by:** " + "; ".join(dict.fromkeys(how[t["how"].split()[0]] for t in T)) + f", and Docling agrees\n\n![PDF page {n}](correct_tables/{n:02d}.jpg)\n")
    for b in task.compact(T): out.append(re.sub(r"</?div[^>]*>", "", ns["table"](b["rows"])).replace("</tr>", "</tr>\n") + "\n")
(HERE / "correct_tables.md").write_text("\n".join(out)); print(len(picks), "pages,", sum(o.startswith("<table") for o in out), "tables")
