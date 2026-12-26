"""Run documents through the whole route. Stop and start it at any time: finished pages are skipped.

    python run.py --phase text                 every phase 1 document
    python run.py --list test_set.txt          documents named in a file, one path per line
    python run.py --phase text --no-ai         the free part only
"""
import argparse
import asyncio
import hashlib
import json
import re
import sqlite3
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import checks
import fix_loop
import read_vision
import sections
from config import BUDGET_USD, CALLS_AT_ONCE, OUT, PDFS, REVIEWER, RUN_DB, START, STRONGER, left_out
from llm import AI, BudgetReached
from page_html import CSS, page_html

COLUMNS = "document,page,rel_path,status,reader,rounds,words,lost,added,language,usd,seconds,fail,note"


def folder_name(rel_path):
    stem = re.sub(r"[^A-Za-z0-9._+-]+", "-", Path(rel_path).stem)[:80]
    return f"{stem}-{hashlib.sha256(rel_path.encode()).hexdigest()[:6]}"


LATIN = {"en", "es", "fr", "pt", "it", "de", "vi", "tl", "ht", "pl", "so", "hm", "sm", "il", "sw", "nl", "ro"}


def _other_script(blocks):
    """Share of letters that are not Latin."""
    text = [c for b in blocks for c in b["text"] + "".join(c for r in b.get("rows", []) for c in r) if c.isalpha()]
    return sum(c > "\u024f" and not "\u1e00" <= c <= "\u1eff" for c in text) / max(1, len(text))


def with_figures(blocks, page_pdf):
    """Mark where each picture is, after the last block above it, so phase 3 can find it."""
    import read_pymupdf
    blocks = [b for b in blocks if b["type"] != "figure"]
    for n, box in enumerate(read_pymupdf.figures(page_pdf), 1):
        above = [i for i, b in enumerate(blocks) if b.get("box") and b["type"] not in ("footer", "watermark") and b["box"][3] <= box[1] + 5 and b["box"][0] < box[2] and b["box"][2] > box[0]]
        blocks.insert(1 + max(above) if above else 0, {"id": f"f{n}", "type": "figure", "text": "", "box": box, "size": 0})
    return blocks


# --- these run in separate processes, because PyMuPDF and Docling can't share one
def prepare(rel_path, page, folder):
    import read_pymupdf
    before = START / folder_name(rel_path) / f"page-{page:03d}" if START else None
    if before and before.with_suffix(".pdf").exists():  # batch 2: go on from the page and the tables the code made
        if not (Path(folder) / "source.png").exists():
            read_pymupdf.split_page(before.with_suffix(".pdf"), 1, folder)
        blocks = [{k: v for k, v in b.items() if k not in ("verdict", "why", "placed", "cells", "how", "indent")} for b in json.loads(before.with_suffix(".json").read_text())]
        return blocks, read_pymupdf.picture_only(Path(folder) / "page.pdf")
    if not (Path(folder) / "source.png").exists():
        read_pymupdf.split_page(PDFS.parent / rel_path, page, folder)
    return read_pymupdf.read(Path(folder) / "page.pdf"), read_pymupdf.picture_only(Path(folder) / "page.pdf")


def with_docling(folder):
    import read_docling
    return read_docling.read(Path(folder) / "page.pdf")


class Runner:
    def __init__(self, use_ai, pages_at_once):
        self.use_ai, self.gate = use_ai, asyncio.Semaphore(pages_at_once)
        self.cpu, self.docling = ProcessPoolExecutor(5), ProcessPoolExecutor(1)
        self.tabs = asyncio.Semaphore(6)
        OUT.mkdir(exist_ok=True)
        self.db = sqlite3.connect(RUN_DB)
        self.db.execute(f"create table if not exists pages({COLUMNS}, primary key(document,page))")
        self.done = {(d, p) for d, p, s in self.db.execute("select document,page,status from pages") if s not in ("free part only", "error")}
        self.finished, self.stop, self.t0 = 0, "", time.time()

    async def picture(self, html, png):
        async with self.tabs:
            tab = await self.browser.new_page(viewport={"width": 820, "height": 1000})
            try:
                await tab.set_content(html)
                tall = await tab.evaluate("document.documentElement.scrollHeight")
                await tab.screenshot(path=str(png), clip={"x": 0, "y": 0, "width": 820, "height": min(tall, 4000)}, full_page=True)
            finally:
                await tab.close()

    async def page(self, rel_path, page):
        document = folder_name(rel_path)
        if (document, page) in self.done or self.stop:
            return
        async with self.gate:
            if self.stop:
                return
            t, folder = time.time(), OUT / document / f"page-{page:03d}"
            try:
                row = await self.route(rel_path, document, page, folder)
            except BudgetReached as e:
                self.stop = str(e)
                return
            except Exception as e:  # one bad page must not stop the rest
                row = {"status": "error", "note": f"{type(e).__name__}: {e}"[:400]}
            row = {"document": document, "page": page, "rel_path": rel_path, "seconds": round(time.time() - t, 1), **row}
            self.db.execute(f"insert or replace into pages values({','.join('?' * 14)})", [row.get(c) for c in COLUMNS.split(",")])
            self.db.commit()
            self.finished += 1
            if self.finished % 50 == 0:
                print(f"{self.finished} pages, {time.time() - self.t0:.0f} s, ${self.ai.spent:.3f}", flush=True)

    async def route(self, rel_path, document, page, folder):
        loop, title = asyncio.get_running_loop(), Path(rel_path).stem
        blocks, scan = await loop.run_in_executor(self.cpu, prepare, rel_path, page, folder)
        printed = checks.second_reading(folder / "page.pdf")
        n = len(checks.words(printed))
        if not self.use_ai:
            result = checks.check(folder / "page.pdf", page_html(blocks, title, page), blocks, printed)
            return self.save(folder, title, page, {"blocks": blocks, "check": result, "verdict": "", "rounds": 0, "usd": 0, "language": "en", "history": [], "trusted": True}, "pymupdf", "free part only")
        best, spent, history = None, 0.0, []
        empty = scan or n < 5 and sum(len(b["text"]) for b in blocks) < 20
        for reader in ("pymupdf", "docling", "vision", "vision, stronger model"):
            language = None
            if reader == "docling":
                if not best["trusted"]:
                    continue  # Docling reads the same broken text layer; go straight to the picture
                blocks = await loop.run_in_executor(self.docling, with_docling, folder)
            if reader == "vision" and not empty and not best["trusted"] and best["language"] not in LATIN:
                continue  # the small model misreads letters of other scripts, and here there is no printed text to correct it
            if reader.startswith("vision"):
                trusted = not empty and best["trusted"]
                blocks, language, usd = await read_vision.read(self.ai, folder, trusted, STRONGER if "stronger" in reader else REVIEWER)  # the words come from the PDF only if they can be trusted
                spent += usd
                seen = sum(checks.letters(" ".join(b["text"] or " ".join(c for r in b["rows"] for c in r) for b in blocks)).values())
                if seen > 2.5 * sum(checks.letters(printed).values()):  # most words are in a picture, not in the text layer
                    best["trusted"] = False
                if reader == "vision" and not (trusted and best["trusted"]) and _other_script(blocks) > 0.1:
                    continue
                if empty and not blocks:
                    return self.save(folder, title, page, {**best, "usd": spent, "history": history}, reader, "blank")
            if reader == "pymupdf" and empty:
                best = {"trusted": False, "blocks": [], "check": checks.check(folder / "page.pdf", page_html([], title, page), [], printed), "verdict": "", "rounds": 0, "language": "en"}
                continue
            if reader == "pymupdf" and _other_script(blocks) > 0.03:
                result = checks.check(folder / "page.pdf", page_html(blocks, title, page), blocks, printed)
                if {"garbled letters", "letters of two scripts in one word"} & set(result["fail"]):  # only the strong model reads these scripts well
                    best = {"trusted": False, "blocks": blocks, "check": result, "verdict": "rebuild", "rounds": 0, "language": "other"}
                    continue
            tried = await fix_loop.fix(self.ai, self.picture, folder, blocks, title, page, reader.replace(", ", "-").replace(" ", "-"), not best or best["trusted"],
                                       STRONGER if language and _other_script(blocks) > 0.1 and not best["trusted"] else REVIEWER)
            spent += tried["usd"]
            history += tried["history"]
            if language:
                tried["language"] = language
            if not (best or tried)["trusted"]:  # the text layer is broken, so comparing with it says nothing
                tried["check"]["fail"] = [f for f in tried["check"]["fail"] if f in ("garbled letters", "no text") and reader.startswith("vision") or not reader.startswith("vision")]
                tried["trusted"] = False
            tried["reader"] = reader
            if reader.startswith("vision") and not tried["trusted"]:  # the wording can't be compared, but the length can
                got = sum(checks.letters(" ".join(b.get("text") or " ".join(c for r in b.get("rows", []) for c in r) for b in tried["blocks"])).values())
                if got < 0.4 * sum(checks.letters(printed).values()):
                    tried["check"]["fail"].append("most of the page is missing")
            if tried["verdict"] == "match" and tried["check"]["fail"] == ["words added"] and tried["check"]["added"] < 0.1:
                tried["check"]["fail"], tried["verdict"] = [], "match, readers differ"  # only one of the two PDF readers finds these words, and the AI sees them
            better = best is None or not best["blocks"] or (tried["verdict"] == "rebuild", *checks.score(tried["check"])) < (best["verdict"] == "rebuild", *checks.score(best["check"]))
            best = tried if better else best
            if not tried["check"]["fail"] and tried["verdict"] != "rebuild":
                best = tried
                break
        result, last = best["check"], best["verdict"]
        if set(result["fail"]) == {"tables"} and last != "rebuild":
            status = "tables need a look"
        elif result["fail"] or last == "rebuild":
            status = "needs a person"
        elif last == "match":
            status = "clean" if best["rounds"] == 1 and best["reader"] == "pymupdf" else "fixed"
        else:
            status = "passed with notes"  # the free checks pass, but the AI's last remarks could not all be settled
        return self.save(folder, title, page, {**best, "usd": spent, "history": history}, best["reader"], status)

    def save(self, folder, title, page, r, reader, status):
        r["blocks"] = with_figures(r["blocks"], folder / "page.pdf")
        (folder / "page.html").write_text(page_html(r["blocks"], title, page, r["language"]), encoding="utf-8")
        (folder / "blocks.json").write_text(json.dumps(r["blocks"], ensure_ascii=False, indent=1), encoding="utf-8")
        note = "; ".join(str(x) for h in r["history"][-1:] for x in h["left_over"])[:500]
        (folder / "check.json").write_text(json.dumps({"status": status, "reader": reader, "language": r["language"], "text_layer_sound": r["trusted"], "numbers_put_right": r.get("snapped", []), **r["check"], "history": r["history"]}, ensure_ascii=False, indent=1), encoding="utf-8")
        return {"status": status, "reader": reader, "rounds": r["rounds"], "words": r["check"]["words"], "lost": r["check"]["lost"], "added": r["check"]["added"],
                "language": r["language"], "usd": round(r["usd"], 6), "fail": ", ".join(r["check"]["fail"]), "note": note}

    async def document(self, rel_path, pages):
        await asyncio.gather(*(self.page(rel_path, p) for p in pages))
        if not self.stop:
            join_document(OUT / folder_name(rel_path), Path(rel_path).stem)

    async def run(self, jobs):
        from playwright.async_api import async_playwright
        self.ai = AI(at_once=CALLS_AT_ONCE)
        async with async_playwright() as p:
            self.browser = await p.chromium.launch()
            await asyncio.gather(*(self.document(r, ps) for r, ps in jobs))
            await self.browser.close()
        print(f"finished {self.finished} pages in {time.time() - self.t0:.0f} s, ${self.ai.spent:.3f} spent in all", self.stop)


def join_document(folder, title):
    """document.html, from the pages, then chunks.jsonl, from the HTML alone."""
    pages, languages, bodies = {}, {}, []
    out = left_out(document=folder.name)
    for f in sorted(folder.glob("page-*/page.html")):
        n = int(f.parent.name[5:])
        if out(n, read=True):
            continue
        pages[n] = f.read_text(encoding="utf-8")
        languages[n] = json.loads((f.parent / "check.json").read_text())["language"]
        body = pages[n][pages[n].index("<article"):pages[n].index("</article>") + 10]
        bodies.append(re.sub(r' id="(b\d+)"', rf' id="p{n}-\1"', body))
    (folder / "document.html").write_text(f'<!doctype html>\n<html><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style></head><body>\n' + "\n<hr>\n".join(bodies) + "\n</body></html>\n", encoding="utf-8")
    return sections.write(pages, folder.name, folder / "chunks.jsonl", languages)


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.set_start_method("spawn")  # Linux copies the running program instead: the copies hold the browser's pipe open, and the run never ends
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--phase")
    a.add_argument("--list")
    a.add_argument("--no-ai", action="store_true")
    a.add_argument("--at-once", type=int, default=40)
    args = a.parse_args()
    import pick
    if args.list:
        wanted = [l.split("\t") for l in Path(args.list).read_text().splitlines() if l.strip() and not l.startswith("#")]
        jobs = [(w[0], [int(x) for x in w[1].split(",")] if len(w) > 1 else pick.pages_of(w[0])) for w in wanted]
    elif args.phase:
        jobs = [(r, pick.pages_of(r)) for r in pick.documents(args.phase)]
    else:
        sys.exit(a.format_help())
    print(f"{len(jobs)} documents, {sum(len(p) for _, p in jobs)} pages, budget ${BUDGET_USD:.2f}", flush=True)
    asyncio.run(Runner(not args.no_ai, args.at_once).run(jobs))
