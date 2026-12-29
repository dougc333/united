"""9b_dataflywheel.md: results, data preparation and the 36 checked pages. The text is fixed here, the tables come from the saved answers. No model."""
import json, random, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / "colab"))
import task, corpus_count as cc
from correct_md import show
TEXT = (HERE / "nineb_text.md").read_text()
used = {(x["rel"], x["page"]) for x in json.loads((HERE / "curve/sets.json").read_text())["pages"]}
e2 = json.loads((HERE / "exp2.json").read_text()); held = {x[3] for s in ("dev_exact", "test_exact", "dev_hard") for x in e2[s]} | set(e2["moved_out_of_train"])
fail = set(json.loads((HERE / "position.json").read_text())["checked 20"]); pages = []
for doc, page, rel, fam in random.Random(20).sample(json.loads((HERE / "exp1.json").read_text())["train_tables"], 20):
    b = task.compact(json.loads((cc.O / doc / f"page-{page:03d}/blocks.json").read_text())); k = f"{doc}/page-{page:03d}"
    why = "yes" if (rel, page) in used else "no, its document family is held out for dev and test" if fam in held else "no, Spanish" if cc.spanish(b) else "no, it fails the position check" if k in fail else "no, left out by the later filters"
    pages.append((rel, page, cc.KINDS.get(rel, "other"), b, why, k in fail))
for x in json.loads((HERE / "curve/check16.json").read_text()): pages.append((x["rel"], x["page"], x["kind"], x["blocks"], "yes" if (x["rel"], x["page"]) in used else "no, left out by the later filters", False))
index = ["| No. | Document | Page | Kind | Tables | Used to train the 9B |", "|---|---|---|---|---|---|"]; body = []
for n, (rel, page, kind, b, why, bad) in enumerate(pages, 1):
    t = [x["rows"] for x in b if x["type"] == "table"]; index.append(f"| {n} | {Path(rel).stem} | {page} | {kind} | {len(t)} | {why} |")
    note = ["**Known slip:** in the PDF, \"Transporte de rutina\" spans the first two columns and the title row spans all three. The answer has an empty cell in both places. Every text is in its right row and column.\n"] if n == 1 else []
    if bad and n != 1: note = ["The later position check does not confirm this page: Docling puts at least one cell elsewhere. dc marked the table correct.\n"]
    body += [f"### {n}. {Path(rel).stem}, page {page}\n", f"Kind: {kind}. Checked by dc on 25 December 2026: correct. Used to train the 9B: {why}. PDF: [{Path(rel).name}](https://{rel[5:]}), page {page}.\n", *note]
    for r in t: w = max(map(len, r)); r = [q + [""] * (w - len(q)) for q in r]; body.append("\n".join(["| " + " | ".join(map(show, r[0])) + " |", "|" + "---|" * w, *("| " + " | ".join(map(show, q)) + " |" for q in r[1:])]) + "\n")
(HERE / "9b_dataflywheel.md").write_text(TEXT.replace("@INDEX@", "\n".join(index)) + "\n" + "\n".join(body))
print(len(pages), "pages", sum(len([b for b in p[3] if b["type"] == "table"]) for p in pages), "tables"); print("\n".join(index))
