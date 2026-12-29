"""Pack the last round for Colab: colab2/last.zip. No model.   /Users/dc/geha/.venv/bin/python pack2.py"""
import collections as C, json, shutil, sys, tempfile, zipfile
from multiprocessing import Pool
from pathlib import Path
import pack
from damage import spoil
HERE = Path(__file__).resolve().parent; STEPS = (3, 4, 4, 5)
pack.spoil = lambda key, stored, blocks: spoil(key, stored, blocks, STEPS)


def main():
    pick = json.loads((HERE / "exp2.json").read_text()); tmp = Path(tempfile.mkdtemp()); [(tmp / d).mkdir() for d in ("pictures", "pdf", "src", "code")]
    with Pool(8) as pool: got = pool.map(pack.one, [(g, *x, str(tmp)) for g in ("dev_exact", "dev_hard", "test_exact") for x in pick[g]], 4)
    sets = C.defaultdict(list)
    for g, r in got: sets[g].append(r)
    for s, v in sets.items(): (tmp / f"{s}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in v))
    for f in tmp.glob("pictures/*-[ab].jpg"): f.unlink()  # this round has no enlarged page
    with zipfile.ZipFile(HERE / "colab/rounds.zip") as z:  # the same frozen checks as in round 1
        for n in z.namelist():
            if n.startswith("work/src/") or n in ("work/code/hard.py", "work/code/task.py", "work/code/rounds.py"): (tmp / n[5:]).write_bytes(z.read(n))
    shutil.copyfile("/Users/dc/plan_united/harness/table_harness/pipelines/check_spec.py", tmp / "src/check_spec.py"); shutil.copytree(HERE / "specs", tmp / "specs")
    for f in ("last.py", "start2.py"): shutil.copyfile(HERE / "colab2" / f, tmp / "code" / f)
    shutil.copyfile(HERE / "rounds/round-2/plan.md", tmp / "plan.md"); z = HERE / "colab2/last.zip"
    with zipfile.ZipFile(z, "w") as o:
        for f in sorted(tmp.rglob("*")):
            if f.is_file(): o.write(f, f"work/{f.relative_to(tmp)}", zipfile.ZIP_STORED if f.suffix == ".jpg" else zipfile.ZIP_DEFLATED)
    shutil.rmtree(tmp); print(f"{z.stat().st_size / 1e6:.0f} MB", {s: dict(C.Counter(r["kind"] for r in v)) for s, v in sets.items()})


if __name__ == "__main__": main()
