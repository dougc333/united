"""Lay out every correction round of every page in runs/, like geha/crawl_dir/runs. No AI calls.

    python rounds.py                 every finished document
    python rounds.py NAME [NAME...]  documents whose folder name starts with NAME

runs/phase-1-text/<document>/<run>/
    run-manifest.json      where it came from, which model read it
    qc-report.json         status of the document, and the table review once table_review.py has run
    input/                 the PDF's path and checksum (the PDF is not copied)
    candidate/             the final document.html and chunks.jsonl
    pages/page-003/        page-manifest.json, final.html, and one folder a round:
        iterations/iteration-000/page.html                 as first read from the PDF, before any AI
        iterations/iteration-001/page.html, findings.json  after round 1: what the AI asked for, what was refused and why, the checks before it
        iterations/iteration-003-docling-first-reading/    where the page was started again with another reader

The rounds are not stored as pages while running: check.json keeps each round's edits. Here the same code (run.py, fix_loop.py) runs again
with those saved answers in place of the AI, so each step comes out as it was. "exact" in page-manifest.json says the last one equals the saved page.
"""
import asyncio
import hashlib
import json
import shutil
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import checks
import fix_loop
import read_vision
from config import HOME, OUT, PDFS, REVIEWER, RUN_DB, STRONGER
from page_html import page_html
from run import Runner, with_figures

RUNS = HOME / "runs/phase-1-text"


class SavedAnswers:
    """Stands in for the AI: gives back the answers kept in check.json, in order."""
    def __init__(self, history, language, folder):
        self.history, self.language, self.folder, self.at = history, language, folder, -1

    async def ask(self, model, system, parts, max_tokens=6000):
        if system == read_vision.SYSTEM:
            key = hashlib.sha256(f"{model}|{system}|{max_tokens}".encode())
            for p in parts:
                key.update(p.encode() if isinstance(p, str) else p.read_bytes())
            f = OUT / "ai/replies" / f"{key.hexdigest()}.json"
            if not f.exists():
                raise LookupError("the reply that read this page from its picture was not kept")
            return json.loads(f.read_text())["reply"], 0.0
        if system == fix_loop.CONFIRM:
            yes = self.history[self.at].get("confirmed_from_picture") or []
            lines = [l.partition(". ") for l in parts[-1].split("\n")]
            return {"answers": [{"n": int(n), "printed": t in yes} for n, _, t in lines if n.isdigit()]}, 0.0
        self.at += 1
        r = self.history[self.at]
        return {"verdict": r["verdict"], "edits": r["edits"], "left_over": r["left_over"], "language": self.language}, 0.0


class Replay(Runner):
    def __init__(self, ai, docling_pool):  # no database, no browser
        self.use_ai, self.ai, self.shots, self.cpu, self.docling = True, ai, [], None, docling_pool

    async def picture(self, html, png):
        self.shots.append((png.stem.removeprefix("render-"), html))

    def save(self, folder, title, page, r, reader, status):
        self.last = with_figures(r["blocks"], folder / "page.pdf")
        return {}


def replay(rel_path, document, page, status, reader):
    folder = OUT / document / f"page-{page:03d}"
    kept = json.loads((folder / "check.json").read_text())
    r = Replay(SavedAnswers(kept["history"], kept["language"], folder), None)
    problem = ""
    try:
        real = fix_loop.fix

        async def fix(ai, picture, folder, blocks, title, page_no, tag, *more):  # also keep the page each reader ended with
            got = await real(ai, picture, folder, blocks, title, page_no, tag, *more)
            r.shots.append((f"{tag}-end", page_html(got["blocks"], title, page_no, got["language"])))
            return got
        fix_loop.fix = fix
        try:
            asyncio.run(r.route(rel_path, document, page, folder))
        finally:
            fix_loop.fix = real
        old = folder / "before-table-fix"
        exact = r.last == json.loads(((old if old.exists() else folder) / "blocks.json").read_text())
    except Exception as e:
        exact, problem = False, f"{type(e).__name__}: {e}"[:200]
    return kept, r.shots, exact, problem


def table_fix(folder, to, n, kept):
    """The code's repair of tables (fix_tables.py) is a round of its own, after the AI's."""
    if (folder / "before-table-fix").exists():
        n += 1
        d = to / "iterations" / f"iteration-{n:03d}-code-table-fix"
        d.mkdir()
        (d / "findings.json").write_text(json.dumps({"round": n, "reader": "code", "edits": kept["table_fix"]}, ensure_ascii=False, indent=1))
        shutil.copyfile(folder / "page.html", d / "page.html")
    return n


def lay_out(job):
    rel_path, document, run_id, rows = job
    base = RUNS / document / run_id
    n_exact = n_rounds = 0
    pages = []
    for page, status, reader, model in rows:
        kept, shots, exact, problem = replay(rel_path, document, page, status, reader)
        to = base / "pages" / f"page-{page:03d}"
        shutil.rmtree(to, ignore_errors=True)
        (to / "iterations").mkdir(parents=True)
        final = (OUT / document / f"page-{page:03d}" / "page.html").read_text()
        (to / "final.html").write_text(final)
        n = 0  # rounds so far
        for i, (tag, html) in enumerate(shots):
            who, _, k = tag.rpartition("-")  # k is the round this reader is about to start, or "end"
            if k == "1":
                d = to / "iterations" / (f"iteration-{n:03d}" if not n else f"iteration-{n:03d}-{who}-first-reading")
                d.mkdir()
            else:
                n += 1
                d = to / "iterations" / f"iteration-{n:03d}"
                d.mkdir()
                (d / "findings.json").write_text(json.dumps(kept["history"][n - 1], ensure_ascii=False, indent=1))
            (d / "page.html").write_text(html)
        k = n
        n = table_fix(OUT / document / f"page-{page:03d}", to, n, kept)
        readers = [h["reader"] for h in kept["history"]] + ["code"] * (n - k)
        info = {"page": page, "status": status, "reader": reader, "model": model, "rounds": n, "readers_by_round": readers,
                "exact": exact, "problem": problem, "source_page": str(OUT / document / f"page-{page:03d}" / "page.pdf")}
        (to / "page-manifest.json").write_text(json.dumps(info, indent=1))
        pages.append(info)
        n_exact += exact
        n_rounds += n
    (base / "input").mkdir(parents=True, exist_ok=True)
    (base / "candidate").mkdir(exist_ok=True)
    pdf = PDFS.parent / rel_path
    sha = hashlib.sha256(pdf.read_bytes()).hexdigest() if pdf.exists() else None
    (base / "input/source-reference.json").write_text(json.dumps({"source": str(pdf), "still_there": pdf.exists(), "sha256": sha}, indent=1))
    if sha:
        (base / "input/source.sha256").write_text(f"{sha}  {pdf.name}\n")
    for f in ("document.html", "chunks.jsonl"):
        if (OUT / document / f).exists():
            shutil.copyfile(OUT / document / f, base / "candidate" / f)
    count = {}
    for p in pages:
        count[p["status"]] = count.get(p["status"], 0) + 1
    (base / "run-manifest.json").write_text(json.dumps({"schema_version": 1, "run_id": run_id, "family": "phase-1-text", "document_id": document, "source": rel_path, "source_sha256": sha,
                                                        "candidate": "candidate", "qc_report": "qc-report.json", "models": sorted({p["model"] for p in pages})}, indent=1))
    old = json.loads((base / "qc-report.json").read_text()) if (base / "qc-report.json").exists() else {}
    (base / "qc-report.json").write_text(json.dumps({**old, "source_sha256": sha, "page_count": len(pages), "pages_by_status": count, "correction_rounds": n_rounds,
                                                     "rounds_rebuilt_exactly": n_exact}, indent=1))
    return document, len(pages), n_exact, n_rounds, [(p["page"], p["reader"], p["problem"]) for p in pages if not p["exact"]]


def main(names):
    db = sqlite3.connect(f"file:{RUN_DB}?mode=ro", uri=True)
    has = db.execute("select 1 from sqlite_master where name='colab_pages'").fetchone()
    colab = set(db.execute("select document,page from colab_pages")) if has else set()
    by = {}
    for d, p, rel, s, r in db.execute("select document,page,rel_path,status,reader from pages where status not in ('error','free part only') order by document,page"):
        if not names or any(d.startswith(n) for n in names):
            by.setdefault((d, rel), []).append((p, s, r or "", "open model on Colab" if (d, p) in colab else "claude-haiku-5.5 and claude-sonnet-5.6 through Nous"))
    jobs = [(rel, d, "2026-12-25", rows) for (d, rel), rows in by.items()]
    pages = exact = rounds = 0
    bad = []
    with ProcessPoolExecutor(7) as ex:
        for d, n, e, k, no in ex.map(lay_out, jobs, chunksize=2):
            pages, exact, rounds = pages + n, exact + e, rounds + k
            bad += [(d, *x) for x in no]
    f, done = RUNS / "not-exact.json", {d for d, _ in by}
    others = [b for b in json.loads(f.read_text()) if b[0] not in done] if f.exists() else []
    f.write_text(json.dumps(sorted(others + [list(b) for b in bad]), indent=1))
    print(f"{len(jobs)} documents, {pages} pages, {rounds} rounds; {exact} pages rebuilt exactly, {len(bad)} not")
    for b in bad[:12]:
        print("  ", b)


if __name__ == "__main__":
    main(sys.argv[1:])
