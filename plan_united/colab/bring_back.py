"""On the Mac: add the pages finished on Colab to out/. Run: python bring_back.py ~/Downloads/results_full.tar.gz
Pages already finished here are never replaced."""
import re, shutil, sqlite3, sys, tarfile, tempfile
from pathlib import Path
HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "src"))
import pick, read_pymupdf
from config import OUT, PDFS, RUN_DB
from run import COLUMNS, folder_name, join_document
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    with tarfile.open(sys.argv[1]) as t: t.extractall(tmp, filter="data")
    new = sqlite3.connect(tmp / "run.db").execute(f"select {COLUMNS} from pages where status != 'error'").fetchall()
    db = sqlite3.connect(RUN_DB); db.execute("create table if not exists colab_pages(document, page, primary key(document, page))")
    done = {(d, p) for d, p in db.execute("select document,page from pages where status != 'error'")}
    n, touched = 0, {}
    for row in new:
        d, p, rel = row[0], int(row[1]), row[2]
        if (d, p) in done or not re.fullmatch(r"pdfs/[^\0]+", rel) or ".." in rel or d != folder_name(rel): continue
        src, dst = tmp / d / f"page-{p:03d}", OUT / d / f"page-{p:03d}"
        dst.mkdir(parents=True, exist_ok=True)
        if not (dst / "source.png").exists(): read_pymupdf.split_page(PDFS.parent / rel, p, dst)
        for f in ("page.html", "blocks.json", "check.json"): shutil.copyfile(src / f, dst / f)
        db.execute(f"insert or replace into pages values({','.join('?' * len(row))})", row); db.execute("insert or ignore into colab_pages values(?,?)", (d, p))
        n += 1; touched[d] = rel
    db.commit()
    for d, rel in touched.items(): join_document(OUT / d, Path(rel).stem)
print(f"added {n} pages in {len(touched)} documents")
