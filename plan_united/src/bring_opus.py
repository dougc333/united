"""Put pages that Claude corrected (the demo in united/colab_ui/claude) into out/. The pages they replace are kept in out_before_claude/.

    python bring_opus.py /Users/dc/united/colab_ui/claude/test
"""
import json
import shutil
import sqlite3
import sys
from pathlib import Path

from checks import check
from config import HOME, left_out
from run import join_document

SRC, OUT, KEPT = Path(sys.argv[1]), HOME / "out", HOME / "out_before_claude"
new, db = sqlite3.connect(f"file:{SRC / 'run.db'}?mode=ro", uri=True), sqlite3.connect(OUT / "run.db")
names = [r[1] for r in db.execute("pragma table_info(pages)")]
summary, touched, n = json.loads((SRC / "summary.json").read_text()), {}, 0
for row in new.execute(f"select {','.join(names)} from pages").fetchall():
    r = dict(zip(names, row))
    key = f"{r['document']}/page-{int(r['page']):03d}"
    s = summary.get(key, {})
    if s.get("group") != "colab wrong" or s.get("final") != 0 or left_out(rel_path=r["rel_path"])(int(r["page"])):
        print("not taken:", key, s.get("group"), s.get("final"))
        continue
    src, dst = SRC / key, OUT / key
    if not (KEPT / key).exists():
        shutil.copytree(dst, KEPT / key)
    for f in ("page.html", "blocks.json", "check.json"):
        shutil.copyfile(src / f, dst / f)
    c = check(dst / "page.pdf", (dst / "page.html").read_text(encoding="utf-8"), json.loads((dst / "blocks.json").read_text(encoding="utf-8")))
    print("taken:", key, "| code:", c["fail"] or "ok", c.get("missing", [])[:6], c.get("extra", [])[:6])
    db.execute(f"insert or replace into pages values({','.join('?' * len(row))})", row)
    touched[r["document"]] = r["rel_path"]
    n += 1
db.commit()
for d, rel in touched.items():
    join_document(OUT / d, Path(rel).stem)
print(n, "pages from Claude in", len(touched), "documents")
