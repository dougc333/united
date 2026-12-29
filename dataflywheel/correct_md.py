"""correct_tables_plain.md: the 20 checked tables as real Markdown tables, readable without pictures. No model."""
import json, random, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / "colab"))
import task
show = lambda c: "*(joined with left)*" if c == "<<" else "*(joined with above)*" if c == "^^" else " ".join(c.replace("\n", " ").split()).replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;").replace("*", "\\*").replace("$", "\\$")
if __name__ == "__main__":
    picks = random.Random(20).sample(json.loads((HERE / "exp1.json").read_text())["train_tables"], 20)
    out = ["# 20 tables marked correct\n", "dc checked these 20 pages against their PDF pages and marked all of them correct on 25 December 2026. PyMuPDF with our own code made the tables, and Docling confirmed them. No AI language model wrote them.\n",
           "*(joined with left)* and *(joined with above)* mark a merged cell: it belongs to the cell on its left or above it. An empty cell is empty in the answer.\n", "The version with page pictures is `correct_tables.md` in the same folder on the Mac.\n"]
    for n, (doc, page, rel, _) in enumerate(picks, 1):
        b = task.compact(json.loads(Path(f"/Users/dc/plan_united/out_batch2/{doc}/page-{page:03d}/blocks.json").read_text())); out.append(f"## {n}. {Path(rel).stem}, page {page}\n\nPDF: [{Path(rel).name}](https://{rel[5:]}), page {page}\n")
        for t in b:
            if t["type"] == "table": r = t["rows"]; out.append("\n".join(["| " + " | ".join(map(show, r[0])) + " |", "|" + "---|" * len(r[0]), *("| " + " | ".join(map(show, q)) + " |" for q in r[1:])]) + "\n")
    (HERE / "correct_tables_plain.md").write_text("\n".join(out)); print(len(out))
