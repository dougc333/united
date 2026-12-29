"""Pack the training pages of curve/sets.json for Colab: colab3/curve.zip. No model.   /Users/dc/geha/.venv/bin/python pack3.py [HOW MANY PAGES]
Dev and test pages and the scoring code are those of the last round and are not packed again."""
import collections as C, hashlib, json, shutil, sys, tempfile, zipfile
from multiprocessing import Pool
from pathlib import Path
import pymupdf
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / "colab"))
import corpus_count as cc, make_sets, task
from damage import spoil
pymupdf.TOOLS.mupdf_display_errors(False); STEPS = (1, 2, 3, 4, 5)  # one to five errors in a damaged table; dev and test have three to five


def one(j):
    x, right, out = j; key = f"{x['document'] or x['rel']}/page-{x['page']:03d}"; f = hashlib.md5(key.encode()).hexdigest()[:12]
    with pymupdf.open(HERE.parent / x["rel"]) as d:
        d.select([x["page"] - 1]); p = d[0]
        if p.rotation: p.remove_rotation()
        p.get_pixmap(dpi=int(1700 * 72 / max(p.rect.width, p.rect.height)), alpha=False).pil_save(Path(out) / "pictures" / f"{f}.jpg", quality=80); stored = p.get_text()
    kind, words, draft = spoil(key, stored, right, STEPS)
    return {"key": key, "file": f, "family": x["family"], "kind": kind, "stored": words, "draft": draft, "answer": right}


def main(n=None):
    sets = json.loads((HERE / "curve/sets.json").read_text()); pages = sets["pages"][:n]; tmp = Path(tempfile.mkdtemp()); (tmp / "pictures").mkdir(); (tmp / "code").mkdir()
    right = {(x["rel"], x["page"]): x["blocks"] for x in cc.rest()}
    of = lambda x: task.compact(json.loads((cc.O / x["document"] / f"page-{x['page']:03d}/blocks.json").read_text()) if x["document"] else right[x["rel"], x["page"]])
    with Pool(7) as pool: got = pool.map(one, [(x, of(x), str(tmp)) for x in pages], 8)
    (tmp / "train.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in got)); (tmp / "plan.json").write_text(json.dumps({"sizes": [min(s, len(got)) for s in sets["sizes"]] if not n else [n // 2, n], "passes": 3}))
    for f in ("train3.py", "curve.py", "start3.py"): shutil.copyfile(HERE / "colab3" / f, tmp / "code" / f)
    shutil.copyfile(HERE / "colab/task.py", tmp / "code/task.py"); shutil.copyfile(HERE / "colab2/last2.py", tmp / "code/last2.py"); z = HERE / ("colab3/try.zip" if n else "colab3/curve.zip")
    if (HERE / "curve/plan.md").exists(): shutil.copyfile(HERE / "curve/plan.md", tmp / "plan.md")
    with zipfile.ZipFile(z, "w") as o:
        for f in sorted(tmp.rglob("*")):
            if f.is_file(): o.write(f, f"work/{f.relative_to(tmp)}", zipfile.ZIP_STORED if f.suffix == ".jpg" else zipfile.ZIP_DEFLATED)
    shutil.rmtree(tmp); print(z.name, f"{z.stat().st_size / 1e6:.0f} MB", len(got), "pages", dict(C.Counter(r["kind"] for r in got)), "| damaged input alone is wrong on", sum(task.score(r["draft"], r["answer"])["wrong"] for r in got), "| longest", max(len(json.dumps(r)) for r in got))


if __name__ == "__main__": main(int(sys.argv[1]) if len(sys.argv) > 1 else None)
