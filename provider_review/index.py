"""Keeps data/index.db up to date with what the provider workflow writes. Reads providers/out, never writes there.

server.py starts this as its own slow-running process (nice 15), so that the site stays quick while documents come in.
For every document the newest full read is used if there is one, otherwise the newest sample."""
from __future__ import annotations

import csv
import fcntl
import gzip
import hashlib
import heapq
import json
import os
import re
import sqlite3
import sys
import time
from collections import Counter
from itertools import groupby
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "providers/out"
DB = Path(os.environ.get("INDEX", HERE / "data/index.db"))
CORPUS = ROOT / "rsi/data/corpus.db"
TAKE = re.compile(r"sample|extra|(full|extra-full)[0-9]*(-all)?")     # runs that count; the others are trials
FINAL_RUNS = ("v3-all", "extra-v3")
FINAL = Path(os.environ.get("FINAL", HERE / "data/v3.db"))               # the final data with the footnote meanings, made by build_final.py
RANDOM_KEEP = 600                 # random pages kept for each layout; the site uses the first ones that hold providers
COLS = ("name", "group", "npi", "provider_id", "license", "specialty", "section", "county", "address", "city", "state", "zip", "phone", "codes", "notes", "accepting")

SCHEMA = f"""
create table if not exists docs(id integer primary key, path text unique, title text, state text, layout text default '', source text, total int,
  run text default '', stamp real default 0, full int default 0, pages int default 0, checked real default 0);
create table if not exists random(layout text, pos int, doc int, page int, primary key(layout, pos)) without rowid;
create table if not exists rows(id integer primary key, doc int, page int, seq int, col int, y real, layout text, {', '.join(f'"{c}" text' for c in COLS)},
  more int, fields text, spill text, problems text, odd text);
create index if not exists rows_page on rows(doc, page);
create index if not exists rows_npi on rows(npi) where npi<>'';
create table if not exists pages(doc int, page int, layout text, kind text, rows int, bad int, odd int, npi int, zip int, phone int, miss_npi int, miss_zip int, miss_phone int,
  extra int, miss_pid int, miss_name int, lost int, risk int, orphans text, primary key(doc, page)) without rowid;
create index if not exists pages_risk on pages(risk) where risk>0;
create table if not exists meta(key text primary key, value text);
create virtual table if not exists search using fts5(name, npi, place, specialty, content='', contentless_delete=1, detail=column, tokenize='unicode61 remove_diacritics 2');
"""


def connect(write=False, file: Path | None = None):
    db = sqlite3.connect(file or DB, timeout=60, check_same_thread=False)
    db.row_factory = sqlite3.Row
    if not write:
        db.execute("pragma query_only=1")
    return db


def mark_of(rows) -> str:
    """A short mark of what was read on a page: (columns, fields) of every entry. It changes when the result changes."""
    return hashlib.md5(json.dumps([[*cols, json.dumps(json.loads(f or "{}"), sort_keys=True)] for cols, f in rows], ensure_ascii=False).encode()).hexdigest()[:16]


def luhn(npi: str) -> bool:
    total = 24
    for i, ch in enumerate(reversed(npi)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "providers"))
import pdfwork  # noqa: E402


def rule(name: str, text: str) -> bool:
    """One of the patterns in providers/steps.py, if that version has it."""
    rx = getattr(pdfwork.steps, name, None)
    return bool(rx and rx.search(text))


def problems(r: dict, missed: dict, has: set, prints_npi: bool, layout: str) -> list[str]:
    """The row checks of providers/steps.py that need one document only. The name check across documents is taken over from the finished run."""
    bad = [] if r["name"] else ["no name"]
    if r["zip"] or missed.get("zip"):
        bad += [f"no {k}" for k in ("address", "zip") if not r[k] and k in has]
    bad += [f"no {k}" for k in ("phone", "npi") if not r[k] and missed.get(k) and (k == "phone" or prints_npi)]
    if rule("NAME_AND_MORE", r["name"]):
        bad.append("more than a name in the name")
    bad += [f"a label inside the {k}" for k in ("name", "group", "address") if rule("LABEL_INSIDE", r[k])]
    if rule("SECTION_ODD", r["section"]):
        bad.append("a person or symbol inside the section heading")
    if not re.fullmatch(r"[A-Z0-9\-]*", r["provider_id"]) or not re.fullmatch(r"\(?\d{3}\)?[ .\-]\s?\d{3}[ .\-]\d{4}|", r["phone"]) and layout != "table":
        bad.append("odd provider ID or phone")
    if hasattr(pdfwork.steps, "odd_web"):
        bad += [f"odd {k} address" for k in ("web", "email") if pdfwork.steps.odd_web(r["fields"].get(k, ""))]
    if r["npi"] and not luhn(r["npi"]):
        bad.append("npi fails its check digit")
    if r.get("extra_city") or r.get("more_npis"):
        bad.append("two providers in one row")
    if len(r["name"]) > 120 or r["fields"].get("unplaced"):
        bad.append("text in no field")
    return bad


def odd(r: dict) -> list[str]:
    """Passes the checks but looks strange. Only used to choose pages worth a look."""
    out = []
    if r["name"] and len(r["name"]) < 4:
        out.append("very short name")
    if len(r["name"]) > 70:
        out.append("very long name")
    if len(r["address"]) > 70:
        out.append("very long address")
    if re.search(r"\d", r["city"]) or len(r["city"]) > 28:
        out.append("strange city")
    return out


def pages_by_doc():
    docs: dict[str, tuple[str, list[int]]] = {}
    with sqlite3.connect(f"file:{CORPUS}?mode=ro", uri=True) as c:
        for p, n in c.execute("select rel_path,page_num from canonical_pages where route_category='provider_directory' order by 1,2"):
            docs.setdefault(p, ("directories", []))[1].append(n)
    extra: dict[str, list[int]] = {}
    with open(ROOT / "providers/extra_pages.csv", newline="") as h:
        for r in csv.DictReader(h):
            extra.setdefault(r["rel_path"], []).append(int(r["page"]))
    for p, ns in extra.items():
        docs.setdefault(p, ("extra", ns))
    return docs


def names(path: str) -> tuple[str, str]:
    """A readable title and the state."""
    stem = Path(path).stem
    m = re.match(r"([A-Z]{2})[-_ ]", stem) or re.search(r"-([A-Z]{2})$", stem) if not re.search(r"-(EN|ES|VT|KO|RU)$", stem) or re.match(r"[A-Z]{2}[-_ ]", stem) else None
    state = m.group(1) if m else "CA" if "/ca-pd/" in path else "WA" if "wa.gov" in path else "NV" if "Nevada" in stem else "OH" if "Ohio" in stem else ""
    title = re.sub(r"\s+", " ", re.sub(r"%20|[-_]", " ", stem)).strip()
    title = re.sub(r"(?<=[a-z])(?=[A-Z][a-z])|(?<=[A-Z]{3})(?=Provider)", " ", title)
    if re.fullmatch(r"EICA\w+", stem):                 # California files are named by number: use the words on the cover
        import pymupdf
        try:
            words = " ".join(pymupdf.open(ROOT / path)[0].get_text().split())
        except Exception:  # noqa: BLE001
            words = ""
        words = re.sub(r"SignatureValue|\bTM\b|®|\b(Provider )?D(irectory|IRECTORY)\b", " ", words)
        words = re.split(r"Directorio|Por favor|of Physicians|This |Toll", words)[0]
        words = " ".join(words.split())[:110].strip(" ,-–")
        title = f"{words} ({stem})" if len(words) > 5 else stem
    return title, state


def layouts() -> dict[str, str]:
    got: dict[str, str] = {}
    for f in sorted(OUT.glob("*/layouts.json"), key=lambda f: f.stat().st_mtime):
        if TAKE.fullmatch(f.parent.name):
            got |= {x["path"]: x["layout"] for x in json.loads(f.read_text())}
    return got


def catalog(db) -> None:
    """All documents, and for each layout a random list of its pages. Made once, so the random check never changes under you."""
    known = {r["path"] for r in db.execute("select path from docs")}
    docs = pages_by_doc()
    for p, (source, ns) in docs.items():
        if p not in known:
            db.execute("insert into docs(path,title,state,source,total) values(?,?,?,?,?)", (p, *names(p), source, len(ns)))
    lay = layouts()
    db.executemany("update docs set layout=? where path=? and layout<>?", [(v, k, v) for k, v in lay.items()])
    have = {r[0] for r in db.execute("select distinct layout from random")}
    ids = {r["path"]: r["id"] for r in db.execute("select id,path from docs")}
    todo: dict[str, list] = {}
    for p, (_, ns) in docs.items():
        l = lay.get(p, "")
        if l and l not in have and l not in ("no list", "other list"):
            todo.setdefault(l, []).extend((hashlib.md5(f"review-1 {p} {n}".encode()).digest(), ids[p], n) for n in ns)
    for l, all_pages in todo.items():
        db.executemany("insert into random values(?,?,?,?)", [(l, i, d, n) for i, (_, d, n) in enumerate(heapq.nsmallest(RANDOM_KEEP, all_pages))])
    db.commit()


def files() -> dict[str, tuple[Path, str, float, int]]:
    """File name -> the best file for that document: (file, run, time, 1 if every page was read)."""
    best: dict[str, tuple] = {}
    for f in OUT.glob("*/rows/*.json.gz"):
        run = f.parent.parent.name
        if not TAKE.fullmatch(run):
            continue
        t = f.stat().st_mtime
        new = (f, run, t, int(run.endswith("-all")))
        if f.name not in best or (new[3], t) > (best[f.name][3], best[f.name][2]):
            best[f.name] = new
    return best


def file_name(path: str) -> str:
    return path.replace("/", "__")[-150:] + ".json.gz"


def load(db, doc: int, f: Path, run: str, stamp: float, full: int) -> None:
    with gzip.open(f, "rt") as h:
        d = json.load(h)
    with db:
        db.execute("delete from search where rowid in (select id from rows where doc=?)", (doc,))
        db.execute("delete from rows where doc=?", (doc,))
        db.execute("delete from pages where doc=?", (doc,))
        missed = {c["page"]: c["missed"] for c in d["checks"]}
        prints_npi = any(c["printed"].get("npi") for c in d["checks"])
        has = {k for r in d["rows"] for k in ("address", "zip") if r[k]} if d["layout"] == "table" else {"address", "zip"}
        n = db.execute("select coalesce(max(id),0) from rows").fetchone()[0]
        bad, strange, rows, words = Counter(), Counter(), [], []
        for i, r in enumerate(d["rows"]):
            n += 1
            p, o = problems(r, missed.get(r["page"], {}), has, prints_npi, d["layout"]), odd(r)
            bad[r["page"]] += bool(p)
            strange[r["page"]] += bool(o)
            spill = [s for s in r["seen"] if s[2] != r["page"]]
            rows.append((n, doc, r["page"], i, r["col"], r["y"], r["layout"], *(str(r[c]) for c in COLS), int(r["more_address"]), json.dumps(r["fields"], ensure_ascii=False) if r["fields"] else "",
                         json.dumps(spill) if spill else "", "; ".join(p), "; ".join(o)))
            words.append((n, f'{r["name"]} {r["group"]}', r["npi"], f'{r["city"]} {r["state"]} {r["zip"]}', f'{r["specialty"]} {r["section"]}'))
        db.executemany(f"insert into rows values({','.join('?' * (12 + len(COLS)))})", rows)
        db.executemany("insert into search(rowid,name,npi,place,specialty) values(?,?,?,?,?)", words)
        for c in d["checks"]:
            pr, mi, ex, b, o = c["printed"], c["missed"], sum(c["extra"].values()), bad[c["page"]], strange[c["page"]]
            lost = int(c["kind"] == "list" and (c["rows"] or any(pr.values())) and any(rule("LOST_NAME", t) for t in c.get("orphans", [])))
            risk = 10 * mi.get("npi", 0) + 6 * b + 3 * mi.get("zip", 0) + 2 * mi.get("phone", 0) + 2 * ex + 2 * o + 5 * mi.get("pid", 0) + 10 * mi.get("name", 0) + 8 * lost
            db.execute(f"insert or replace into pages values({','.join('?' * 19)})", (doc, c["page"], c["layout"], c["kind"], c["rows"], b, o, pr.get("npi", 0), pr.get("zip", 0), pr.get("phone", 0),
                       mi.get("npi", 0), mi.get("zip", 0), mi.get("phone", 0), ex, mi.get("pid", 0), mi.get("name", 0), lost, risk, json.dumps(c.get("orphans", []), ensure_ascii=False)))
        db.execute("update docs set layout=?,run=?,stamp=?,full=?,pages=?,checked=0 where id=?", (d["layout"], run, stamp, full, len(d["checks"]), doc))


def take_checks(db) -> None:
    """A finished run has judged names across all documents and mended cut cities. Take that over, matching rows by their order."""
    for merge in OUT.glob("*/merge.json"):
        run, file = merge.parent.name, merge.parent / "providers.db"
        if not TAKE.fullmatch(run) or not file.exists() or merge.stat().st_mtime < file.stat().st_mtime:
            continue                                       # still being checked or merged
        t = file.stat().st_mtime
        docs = {r["path"]: r["id"] for r in db.execute("select id,path from docs where run=? and checked<? and stamp<=?", (run, t, t))}
        if not docs:
            continue
        theirs = sqlite3.connect(f"file:{file}?mode=ro", uri=True)
        for path, group in groupby(theirs.execute("select path,name,address,city,problems from rows order by id"), key=lambda r: r[0]):
            if path not in docs:
                continue
            doc, new = docs[path], list(group)
            old = db.execute("select id,page,name,address,city,problems,odd from rows where doc=? order by seq", (doc,)).fetchall()
            if len(old) != len(new) or any(a["name"] != b[1] for a, b in zip(old, new)):
                print("rows differ, checks not taken over:", path, flush=True)
                continue
            with db:
                touched = set()
                for a, b in zip(old, new):
                    if (a["address"], a["city"], a["problems"]) != (b[2], b[3], b[4]):
                        db.execute("update rows set address=?,city=?,problems=? where id=?", (b[2], b[3], b[4], a["id"]))
                        if bool(a["problems"]) != bool(b[4]):
                            touched.add(a["page"])
                for p in touched:
                    was, = db.execute("select bad from pages where doc=? and page=?", (doc, p)).fetchone()
                    now, = db.execute("select count(*) from rows where doc=? and page=? and problems<>''", (doc, p)).fetchone()
                    db.execute("update pages set bad=?, risk=risk+? where doc=? and page=?", (now, 6 * (now - was), doc, p))
        with db:
            db.execute("update docs set checked=? where run=? and checked<?", (t, run, t))
        theirs.close()


def once(db) -> int:
    catalog(db)
    best = files()
    docs = {file_name(r["path"]): r for r in db.execute("select * from docs")}
    todo = [(docs[k], v) for k, v in best.items() if k in docs and (v[3], v[2]) > (docs[k]["full"], docs[k]["stamp"])]
    # only something newer or fuller replaces what is shown: while a document is read again, its last full read stays
    if todo:
        try:
            pdfwork.fresh()
        except Exception as e:  # noqa: BLE001
            print("the new reader code does not load yet:", repr(e), flush=True)
    for doc, (f, run, t, full) in sorted(todo, key=lambda x: x[1][2]):
        try:
            load(db, doc["id"], f, run, t, full)
        except (OSError, ValueError, KeyError) as e:
            print("could not load", f.name, repr(e), flush=True)
        time.sleep(.05)
    take_checks(db)
    with db:
        db.execute("insert or replace into meta values('updated',?)", (str(time.time()),))
        db.execute("insert or replace into meta values('runs',?)", (json.dumps(sorted({v[1] for v in best.values()})),))
    return len(todo)


def main() -> None:
    DB.parent.mkdir(exist_ok=True)
    lock = open(DB.with_suffix(".lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return print("another copy is already keeping the index up to date")
    db = connect(write=True)
    db.executescript("pragma journal_mode=wal; pragma synchronous=normal;" + SCHEMA)
    with db:                                               # lists by language in the California directories: names without details, nothing is lost there
        db.execute("update pages set lost=0, risk=risk-8 where lost=1 and rows=0 and npi+zip+phone=0")
    parent = os.getppid()
    while True:
        try:
            n = once(db)
            if n:
                print(time.strftime("%H:%M:%S"), n, "documents loaded", flush=True)
        except (sqlite3.Error, OSError, ValueError) as e:
            print("will try again:", repr(e), flush=True)
        if "--watch" not in sys.argv:
            return
        for _ in range(20):
            time.sleep(1)
            if os.getppid() != parent:                     # the server is gone
                return


if __name__ == "__main__":
    main()
