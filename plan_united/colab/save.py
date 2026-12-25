"""On Colab: save finished pages to Drive (or bring them back). python save.py save|restore OUT DRIVE_FILE
The model's replies are saved too. Pictures and single-page PDFs are left out: the Mac makes them again."""
import os, shutil, sqlite3, sys, tarfile
from pathlib import Path
what, out, drive = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
if what == "restore":
    out.mkdir(parents=True, exist_ok=True)
    if drive.exists():
        with tarfile.open(drive) as t: t.extractall(out, filter="data")
        print("brought back", sqlite3.connect(out / "run.db").execute("select count(*) from pages where status != 'error'").fetchone()[0], "finished pages")
elif (out / "run.db").exists():
    tmp = Path("/tmp") / (drive.name + f".{os.getpid()}")
    copy = Path("/tmp") / f"run-{os.getpid()}.db"
    with sqlite3.connect(out / "run.db") as a, sqlite3.connect(copy) as b: a.backup(b)
    with tarfile.open(tmp, "w:gz", compresslevel=3) as t:
        for f in out.rglob("*"):
            if f.is_file() and f.suffix in (".html", ".json", ".jsonl"): t.add(f, f.relative_to(out))
        t.add(copy, "run.db")
    part = drive.with_name(drive.name + ".part"); shutil.copyfile(tmp, part); os.replace(part, drive); tmp.unlink(); copy.unlink()
