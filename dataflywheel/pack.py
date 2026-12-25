"""Pack pages and code for Colab: pictures, stored words, spoiled drafts, right answers. No model.

    /Users/dc/geha/.venv/bin/python pack.py rounds    colab/rounds.zip: the dev and test pages
    /Users/dc/geha/.venv/bin/python pack.py train     colab/train.zip: the training pages
                                                      Reads exp1.json; PDFs, plan_united and colab_ui are only read
"""
import collections as C, hashlib, json, shutil, sys, tempfile, zipfile
from multiprocessing import Pool
from pathlib import Path
import pymupdf
HERE = Path(__file__).resolve().parent; PLAN, UNITED = Path("/Users/dc/plan_united"), HERE.parent
sys.path.insert(0, str(HERE / "colab"))
import task
from damage import spoil
pymupdf.TOOLS.mupdf_display_errors(False)
SRC = ("checks", "table_notes", "table_review", "read_tables", "blocks", "read_pymupdf", "page_html", "config")  # what the code checks need


def one(j):
    group, doc, page, rel, family, out = j; key = f"{doc}/page-{page:03d}"; f = hashlib.md5(key.encode()).hexdigest()[:12]; out = Path(out)
    right = json.loads((PLAN / "out_batch2" / doc / f"page-{page:03d}" / "blocks.json").read_text())
    with pymupdf.open(UNITED / rel) as d:
        d.select([page - 1]); p = d[0]
        if p.rotation: p.remove_rotation()
        p.get_pixmap(dpi=int(1700 * 72 / max(p.rect.width, p.rect.height)), alpha=False).pil_save(out / "pictures" / f"{f}.jpg", quality=80)
        if not group.startswith("train"):  # upper and lower part, larger
            r = p.rect; z = min(200, int(1700 * 72 / max(r.width, r.height * .54)))
            for s, a, b in (("a", 0, .54), ("b", .46, 1)): p.get_pixmap(dpi=z, clip=pymupdf.Rect(r.x0, r.y0 + r.height * a, r.x1, r.y0 + r.height * b), alpha=False).pil_save(out / "pictures" / f"{f}-{s}.jpg", quality=80)
        stored = p.get_text()
        if not group.startswith("train"):
            for k in ("StructTreeRoot", "Outlines", "Names", "Dests", "AcroForm", "PageLabels"): d.xref_set_key(d.pdf_catalog(), k, "null")  # belongs to the other pages; 18 MB in some files
            d.save(out / "pdf" / f"{f}.pdf", garbage=3, deflate=True)
    if group == "dev_hard": return group, {"key": key, "file": f, "family": family, "kind": "real", "stored": stored, "draft": task.compact(right)}
    kind, words, draft = spoil(key, stored, task.compact(right))
    return group, {"key": key, "file": f, "family": family, "kind": kind, "stored": words, "draft": draft, "answer": task.compact(right)}


def main(what):
    pick = json.loads((HERE / "exp1.json").read_text()); tmp = Path(tempfile.mkdtemp()); [(tmp / d).mkdir() for d in ("pictures", "pdf", "src", "code")]
    jobs = [(g, *x, str(tmp)) for g, v in pick.items() for x in v if g.startswith("train") == (what == "train")]
    with Pool(6) as pool: got = pool.map(one, jobs, 8)
    sets = C.defaultdict(list)
    for g, r in got: sets["train" if g.startswith("train") else g].append(r)
    for s, v in sets.items(): (tmp / f"{s}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in v))
    for n in SRC: shutil.copyfile(PLAN / "src" / f"{n}.py", tmp / "src" / f"{n}.py")
    for f in (HERE / "colab").glob("*.py"): shutil.copyfile(f, tmp / "code" / f.name)
    z = HERE / f"colab/{what}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as o:
        for f in sorted(tmp.rglob("*")):
            if f.is_file(): o.write(f, f"work/{f.relative_to(tmp)}", zipfile.ZIP_STORED if f.suffix == ".jpg" else zipfile.ZIP_DEFLATED)
    shutil.rmtree(tmp); print(z, f"{z.stat().st_size / 1e6:.0f} MB", {s: len(v) for s, v in sets.items()}, {s: dict(C.Counter(r["kind"] for r in v)) for s, v in sets.items()})


if __name__ == "__main__": main(sys.argv[1])
