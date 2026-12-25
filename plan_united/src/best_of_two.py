"""Batch 1's last 39 documents: for each page the free reader's version if it passes every check, else the Colab model's if that passes, else the page is hard.

    python best_of_two.py COLAB_RESULTS_FOLDER      (results_full.tar.gz unpacked)

Writes the winner to out/ (the version it replaces goes to out_before_best/, once), out/run.db, and planning/batch1_hard.csv.
"""
import csv
import json
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf

import checks
import table_notes
from config import HOME, OUT, PDFS, left_out
from hard_languages import of_text
from page_html import page_html
from run import folder_name, join_document
from run_tables import one_page

KEPT = HOME / "out_before_best"


def pages(job):
    rel, wanted, colab = job
    d, title, rows = folder_name(rel), Path(rel).stem, []
    skip = left_out(rel_path=rel)
    with tempfile.TemporaryDirectory() as tmp:
        for p in wanted:
            if skip(p):
                rows.append((d, p, rel, "left out", "", "", ""))
                continue
            f, dst, src = Path(tmp) / "page.pdf", OUT / d / f"page-{p:03d}", Path(colab) / d / f"page-{p:03d}"
            try:
                with pymupdf.open(PDFS.parent / rel) as one:
                    one.select([p - 1])
                    if one[0].rotation:
                        one[0].remove_rotation()
                    text = one[0].get_text()
                    one.save(f, garbage=3, deflate=True)
                lang = {"Spanish": "es"}.get(of_text(text), "en")
                blocks, result, status, why = one_page(f, rel, p, title)
                if status == "passed by code":
                    pick, note = "free", ""
                    html, check = page_html(blocks, title, p, lang), {**result, "status": "clean", "reader": "free", "language": lang}
                elif (src / "blocks.json").exists():
                    blocks = json.loads((src / "blocks.json").read_text())
                    html, check = (src / "page.html").read_text(encoding="utf-8"), json.loads((src / "check.json").read_text())
                    bad = checks.check(f, html, blocks)["fail"] + table_notes.problems(f, blocks, True, check.get("language") in ("ar", "fa", "ur", "he"))["fail"]
                    pick, note = ("colab", "") if not bad and check.get("status") != "needs a person" else ("hard", "; ".join(bad)[:300] or "needs a person")
                    note = note and f"free: {why[0][:120]} | colab: {note}"
                else:
                    pick, note, html, check = "hard", f"free: {'; '.join(why)[:300]} | colab: not read", page_html(blocks, title, p, lang), {**result, "status": "needs a person", "reader": "free", "language": lang}
                if dst.exists() and (dst / "blocks.json").exists() and not (KEPT / d / dst.name).exists():
                    shutil.copytree(dst, KEPT / d / dst.name)
                dst.mkdir(parents=True, exist_ok=True)
                if not (dst / "page.pdf").exists():
                    shutil.copyfile(f, dst / "page.pdf")
                (dst / "blocks.json").write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
                (dst / "page.html").write_text(html, encoding="utf-8")
                (dst / "check.json").write_text(json.dumps(check, ensure_ascii=False), encoding="utf-8")
                rows.append((d, p, rel, pick, note, check.get("language", "en"), check.get("status", "")))
            except Exception as e:
                rows.append((d, p, rel, "error", f"{type(e).__name__}: {e}"[:300], "", ""))
    return rows


if __name__ == "__main__":
    jobs = []
    for l in (HOME / "planning/colab_docs.txt").read_text().splitlines():
        rel, ps = l.split("\t")
        ps = [int(x) for x in ps.split(",")]
        jobs += [(rel, ps[i:i + 60], sys.argv[1]) for i in range(0, len(ps), 60)]
    with ProcessPoolExecutor(6) as pool:
        rows = [r for x in pool.map(pages, jobs) for r in x]
    db = sqlite3.connect(OUT / "run.db")
    for d, p, rel, pick, note, lang, status in rows:
        if pick in ("free", "colab", "hard"):
            db.execute(f"insert or replace into pages values({','.join('?' * 14)})", (d, p, rel, "needs a person" if pick == "hard" else status, {"free": "free", "colab": "colab"}.get(pick, "hard"), 0, None, None, None, lang, 0, 0, note, "best_of_two"))
    db.commit()
    with open(HOME / "planning/batch1_hard.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["rel_path", "page", "language", "why"])
        w.writerows((r[2], r[1], r[5], r[4]) for r in rows if r[3] in ("hard", "error"))
    print(len(rows), Counter(r[3] for r in rows), "hard by language:", Counter(r[5] for r in rows if r[3] == "hard"))
    print("hard, by document:", Counter(r[0][:45] for r in rows if r[3] in ("hard", "error")).most_common(12))
    print([r[4] for r in rows if r[3] == "error"][:5])
    for d, rel in {r[0]: r[2] for r in rows}.items():
        join_document(OUT / d, Path(rel).stem)
