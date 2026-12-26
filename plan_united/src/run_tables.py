"""Batch 2, the part without an AI: every page of the policy and benefit documents, with the tables from read_tables.py.

    python run_tables.py               all documents in planning/batch2_kinds.tsv; finished documents are skipped
    python run_tables.py --list FILE   only these

Writes out_batch2/<document>/page-001/{blocks.json, page.html, check.json} and out_batch2/run.db.
A page passes when the free checks pass and every table's rows and columns fit the PDF. The others get the status "for the model":
their doubtful tables stay in blocks.json with "verdict" and "why", so that the model starts from them.
"""
import argparse
import json
import os
import re
import sqlite3
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pymupdf

import checks
import families
import mend_rows
import read_pymupdf
import read_tables
import table_notes
from config import HOME, PDFS
from page_html import page_html

OUT = Path(os.environ.get("PLAN_OUT2", HOME / "out_batch2"))
GOOD = ("correct", "list")


def one_page(page_pdf, rel_path, page, title):
    """(blocks, check, status, reasons)"""
    tables, _ = read_tables.tables(page_pdf, rel_path, page)
    tables = families.apply(tables, page_pdf, rel_path, page)
    blocks, _ = table_notes.drug_lines(read_pymupdf.read(page_pdf, tables))
    with pymupdf.open(page_pdf) as doc:
        blocks = mend_rows.lone_row(doc[0], blocks, None)
    result = checks.check(page_pdf, page_html(blocks, title, page), blocks)
    bad = [t for t in tables if t["verdict"] not in GOOD]
    why = [*result["fail"], *(f"table: {t['why'][0] if t['why'] else t['verdict']}" for t in bad)]
    apart = read_tables.amounts_apart(blocks)
    if apart:
        why.append(f"an amount is read apart from its text: {apart}")
    if read_pymupdf.picture_only(page_pdf):
        why.append("scan")
    with pymupdf.open(page_pdf) as doc:
        why += families.after(doc[0], blocks, rel_path)
    return blocks, result, "for the model" if why else "passed by code", why


def document(rel_path, only=None):
    from run import folder_name, with_figures
    folder, title, rows = OUT / folder_name(rel_path), Path(rel_path).stem, []
    f = Path(tempfile.gettempdir()) / f"batch2_{os.getpid()}.pdf"
    with pymupdf.open(PDFS.parent / rel_path) as pdf:
        pages = len(pdf)
    for p in only or range(1, pages + 1):
        t0, into = time.time(), folder / f"page-{p:03d}"
        into.mkdir(parents=True, exist_ok=True)
        try:
            with pymupdf.open(PDFS.parent / rel_path) as one:
                one.select([p - 1])  # not insert_pdf: that silently loses Symbol-font bullets
                if one[0].rotation:
                    one[0].remove_rotation()
                one.save(f, garbage=2)
            blocks, result, status, why = one_page(f, rel_path, p, title)
            blocks = with_figures(blocks, f)
            (into / "blocks.json").write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
            (into / "page.html").write_text(page_html(blocks, title, p), encoding="utf-8")
            (into / "check.json").write_text(json.dumps({"status": status, "why": why, **result}, ensure_ascii=False), encoding="utf-8")
            tables = [b for b in blocks if b["type"] == "table"]
            rows.append((folder.name, p, rel_path, status, "; ".join(why)[:400], len(tables), sum(t.get("verdict") in GOOD for t in tables), result["words"], round(time.time() - t0, 2)))
        except Exception as e:  # one bad page must not stop the rest
            rows.append((folder.name, p, rel_path, "for the model", f"error: {type(e).__name__}: {e}"[:400], 0, 0, 0, round(time.time() - t0, 2)))
    return rows


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--list")
    a.add_argument("--again", help="a file with lines: rel_path, tab, pages with commas; reads only these pages again")
    args = a.parse_args()
    if args.again:
        jobs = [l.split("\t") for l in Path(args.again).read_text().splitlines() if l.strip()]
        db = sqlite3.connect(OUT / "run.db")
        with ProcessPoolExecutor(8) as pool:
            for j in [pool.submit(document, r, [int(p) for p in ps.split(",")]) for r, ps in jobs]:
                db.executemany("insert or replace into pages values(?,?,?,?,?,?,?,?,?)", j.result())
        db.commit()
        raise SystemExit(f"read {len(jobs)} documents again")
    wanted = [l.split("\t")[0] for l in Path(args.list).read_text().splitlines() if l.strip()] if args.list else [l.rstrip("\n").split("\t")[3] for l in open(HOME / "planning/batch2_kinds.tsv")]
    OUT.mkdir(exist_ok=True)
    db = sqlite3.connect(OUT / "run.db")
    db.execute("create table if not exists pages(document, page, rel_path, status, why, tables, tables_right, words, seconds, primary key(document, page))")
    done = {r for r, in db.execute("select distinct rel_path from pages")}
    wanted, n, t0 = [w for w in wanted if w not in done], 0, time.time()
    wanted.sort(key=lambda w: -(PDFS.parent / w).stat().st_size)  # the long ones first, so that no single one is left running at the end
    print(len(wanted), "documents", flush=True)
    with ProcessPoolExecutor(8) as pool:
        jobs = {pool.submit(document, w): w for w in wanted}
        for k, j in enumerate(as_completed(jobs), 1):
            try:
                rows = j.result()
            except Exception as e:
                print("ERROR", jobs[j], type(e).__name__, e, flush=True)
                continue
            db.executemany("insert or replace into pages values(?,?,?,?,?,?,?,?,?)", rows)
            db.commit()
            n += len(rows)
            if k % 50 == 0:
                print(k, "documents,", n, "pages,", round(time.time() - t0), "s", flush=True)
    print("finished", n, "pages in", round(time.time() - t0), "s", flush=True)
