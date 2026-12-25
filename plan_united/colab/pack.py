"""On the Mac: put everything Colab needs for the second run into colab/united_colab_2.zip. Run: python pack.py
Holds the code, the PDFs of the documents still to finish, and the English and Spanish test pages with the result Nous gave for them."""
import json, os, sqlite3, sys, zipfile
from pathlib import Path
HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "src"))
import pick
from config import OUT, PDFS, RUN_DB, left_out
from run import folder_name

db = sqlite3.connect(f"file:{RUN_DB}?mode=ro", uri=True)
rows = {(d, p): (s, l) for d, p, s, l in db.execute("select document,page,status,language from pages")}
# Batch 2: the pages run_tables.py could not finish. Each goes as a one-page PDF with the blocks the code made, so the model starts from those.
from run_tables import OUT as OUT2
todo, start = {}, {}
for d, p, r in sqlite3.connect(f"file:{OUT2 / 'run.db'}?mode=ro", uri=True).execute("select document,page,rel_path from pages where status != 'passed by code' order by document,page"):
    todo.setdefault(r, []).append(p); start[d, p] = (r, OUT2 / d / f"page-{p:03d}/blocks.json")
# Text pages finished earlier whose tables don't fit the PDF (planning/again.txt: document, page)
rel_of = dict(db.execute("select distinct document,rel_path from pages"))
again = HOME / "planning/again.txt"
for line in again.read_text().splitlines() if again.exists() else []:
    d, p = line.split("\t")[:2]; p = int(p)
    todo.setdefault(rel_of[d], []).append(p); start[d, p] = (rel_of[d], OUT / d / f"page-{p:03d}/blocks.json")
for r in list(todo):  # pages the person left out
    out_of, all_of = left_out(r), left_out(document=folder_name(r))
    todo[r] = [p for p in todo[r] if not (out_of(p) or all_of(p))]
    if not todo[r]: del todo[r]
tests, reference = [], {}
for line in (HOME / "tests/all_232.txt").read_text().splitlines():
    rel, _, pages = line.partition("\t")
    if not pages: continue
    d = folder_name(rel)
    keep = [int(p) for p in pages.split(",") if rows.get((d, int(p)), ("error", ""))[0] != "error" and rows[d, int(p)][1] in ("en", "es") and (OUT / d / f"page-{int(p):03d}/page.pdf").exists()]
    if keep:
        tests.append(f"{rel}\t{','.join(map(str, keep))}")
        for p in keep: reference[f"{d}/page-{p:03d}"] = rows[d, p][0]
out = HOME / "colab/united_colab_2.zip"
import pymupdf
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
    for f in sorted((HOME / "src").glob("*.py")): z.write(f, f"work2/src/{f.name}")
    for n in ("compare.py", "save.py"): z.write(HOME / "colab" / n, f"work2/colab/{n}")
    z.writestr("work2/todo.txt", "".join(f"{r}\t{','.join(map(str, sorted(ps)))}\n" for r, ps in todo.items())); z.writestr("work2/tests.txt", "\n".join(tests) + "\n")
    z.writestr("work2/reference.json", json.dumps(reference))
    for r in todo:
        with pymupdf.open(PDFS.parent / r) as pdf: n = len(pdf)
        for p in sorted(todo[r]):
            d = folder_name(r)
            with pymupdf.open(PDFS.parent / r) as one:
                one.select([p - 1])
                z.writestr(f"work2/start/{d}/page-{p:03d}.pdf", one.tobytes(garbage=3, deflate=True))
            f = start[d, p][1]
            z.writestr(f"work2/start/{d}/page-{p:03d}.json", f.read_text() if f.exists() else "[]")
    for k in reference:
        for n in ("page.pdf", "source.png"): z.write(OUT / k / n, f"work2/test_pages/{k}/{n}")
        z.write(OUT / k / "page.html", f"work2/reference/{k}.html"); z.write(OUT / k / "blocks.json", f"work2/reference/{k}.json")
print(f"{out}: {out.stat().st_size / 1e6:.0f} MB; {len(todo)} documents, {sum(map(len, todo.values()))} pages to do; {len(reference)} test pages")
