"""The work behind each workflow step, as plain functions. steps 1 to 3 and 5 of the plan. No language model and no paid service;
only PyMuPDF's table finder (grid.py, group.py) uses a small layout network that runs on this computer."""
from __future__ import annotations

import csv
import gzip
import json
import random
import re
import sqlite3
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import groupby
from pathlib import Path

import pymupdf
import pypdfium2 as pdfium

import grid
import group
import layouts as specs
import reader
import records

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "rsi/data/corpus.db"
OUT = Path(__file__).resolve().parent / "out"
SEED = 20261225


# ---------------------------------------------------------------- step 1: documents and layouts
def corpus():
    return sqlite3.connect(f"file:{CORPUS}?mode=ro", uri=True)


@lru_cache(maxsize=1)
def documents() -> dict[str, list[int]]:
    """Path -> its unique pages, for the documents routed as provider directories."""
    docs = defaultdict(list)
    with corpus() as c:
        for path, n in c.execute("select rel_path,page_num from canonical_pages where route_category='provider_directory' order by 1,2"):
            docs[path].append(n)
    for path, pages in extra().items():
        docs.setdefault(path, pages)
    return dict(docs)


@lru_cache(maxsize=1)
def extra() -> dict[str, list[int]]:
    """Provider pages outside those documents: extra_pages.csv, made from the lists of the table work."""
    docs = defaultdict(list)
    with open(Path(__file__).with_name("extra_pages.csv"), newline="") as h:
        for r in csv.DictReader(h):
            docs[r["rel_path"]].append(int(r["page"]))
    return dict(docs)


def paths(source: str, only=()) -> list[str]:
    """source "directories": the documents routed as provider directories. "extra": the provider pages found elsewhere."""
    return [p for p in documents() if (p in extra()) == (source == "extra") and (not only or any(o in p for o in only))]


def group_documents(paths: list[str]) -> list[dict]:
    docs = documents()
    return [group.one(str(ROOT / p), docs[p]) | {"path": p} for p in paths]


# ---------------------------------------------------------------- step 2: read
def file_of(run: str, path: str) -> Path:
    return OUT / run / "rows" / (path.replace("/", "__")[-150:] + ".json.gz")


def printed(pdf, num: int, body, height: float) -> dict[str, Counter]:
    """What a second, unrelated reader (pdfium) finds printed on the page. This is what the rows are checked against."""
    page = pdf[num - 1]
    tp = page.get_textpage()
    if body[3]:
        text = tp.get_text_bounded(left=0, bottom=height - body[3], right=page.get_width(), top=height - body[1])
    else:
        text = tp.get_text_bounded()
    phones = [re.sub(r"\D", "", m.group()) for m in records.PHONE.finditer(text)]
    phones += re.findall(r"Phone:\s*(\d{10})\b", text)
    if not body[3]:
        phones = [re.sub(r"\D", "", p)[-10:] for p in grid.PHONE.findall(text)]
    return {"npi": Counter(re.findall(r"NPI\s*[:#]\s*(\d{10})", text)),
            "zip": Counter(re.findall(r",\s*[A-Z]{2}\s+(\d{5})(?:-?\d{4})?\b", text)), "phone": Counter(phones)}


def printed_ids(pdf, num: int, body, height: float) -> Counter:
    """Provider IDs, found by the second reader."""
    page = pdf[num - 1]
    text = page.get_textpage().get_text_bounded(left=0, bottom=height - body[3], right=page.get_width(), top=height - body[1])
    return Counter(re.findall(r"Provider (?:ID[ \t]*:?|#)[ \t]*([A-Z0-9][A-Z0-9\-]*)[ \t]*[\r\n]", text))


def printed_names(pdf, num: int, degree: str) -> Counter:
    """People printed with a dental degree, found by the second reader anywhere on the page. For lists that have no NPIs."""
    text = pdf[num - 1].get_textpage().get_text_bounded()
    return Counter(plain(m) for m in re.findall(rf"^([^\r\n]*?[A-Za-z]{{2}}[^\r\n]*?), ?(?:{degree})\b", text, re.M))


def plain(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


CONTACT = re.compile(r"TTY|Member Services|Customer Service|Servicios para Miembros|Civil Rights|Nondiscrimination|discrimina", re.I)


def runs_of(nums: list[int]) -> list[tuple[int, int]]:
    out = []
    for n in nums:
        if out and n - out[-1][1] <= 2:
            out[-1] = (out[-1][0], n)
        else:
            out.append((n, n))
    return out


def letters(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.lower())[:15]


def headings_before(doc, layout: str, first: int, known: dict, beat=lambda *_: None) -> dict:
    """The county and specialty that hold where page `first` starts. Their heading can stand many pages earlier, on pages that are left out because
    another directory has the same page. Goes back until both are found, or to the start of the section. known: the headings of the pages seen so far."""
    def page(n):
        if n not in known:
            p, keep = reader.read(doc, n, layout), []
            for l in p.lines:                                # the headings, and one line for everything that stands between two of them
                if l.heading or not keep or keep[-1].heading:
                    keep.append(l)
            p.lines, p.foot = keep, ""
            known[n] = p
            beat(n)
        return known[n]

    section, need, n = letters(page(first).section), {"specialty", "county"}, first - 1
    while need and n >= 1 and page(n).kind in ("list", "other") and (page(n).kind == "other" or not section or letters(page(n).section) in (section, "")):
        need -= {l.heading for l in page(n).lines}
        n -= 1
    head = records.NO_HEADING.copy()
    records.rows_from([page(k) for k in range(n + 1, first)], head)
    return head


def fill_headings(run: str, path: str, layout: str, beat=lambda *_: None) -> dict:
    """For a file read before headings_before existed: the entries of each stretch of pages that stand before its first heading."""
    f = file_of(run, path)
    with gzip.open(f, "rt") as h:
        d = json.load(h)
    doc, known, done = pymupdf.open(str(ROOT / path)), {}, Counter()
    for first, last in runs_of(sorted(c["page"] for c in d["checks"])):
        mine = [r for r in d["rows"] if first <= r["page"] <= last and r["layout"] in specs.COLUMNS and (not r["specialty"] or r.get("county_from") in ("", "page head"))]
        if not mine or first == 1:
            continue
        head = headings_before(doc, layout, first, known, beat)
        for r in mine:
            if not r["specialty"] and head["specialty"]:
                r["specialty"] = head["specialty"]
                done["specialty"] += 1
            if r["county_from"] in ("", "page head") and head["county"]:
                done["county"] += 1
                done["county changed"] += r["county"] != head["county"]
                r["county"], r["county_from"] = head["county"], "heading"
    if done:
        tmp = f.with_suffix(".part")
        with gzip.open(tmp, "wt") as h:
            json.dump(d, h)
        tmp.replace(f)
    return dict(done)


def read_document(run: str, path: str, layout: str, per_doc: int, beat=lambda *_: None, only: list[int] | None = None) -> dict:
    """Read the chosen pages of one document (per_doc 0: all unique pages) and check each page. Writes one file; safe to repeat."""
    pages = only or documents()[path]
    want = pages if not per_doc else sorted(random.Random(f"{SEED}{path}").sample(pages, min(per_doc, len(pages))))
    known = {}
    wanted, rows, checks, feet = set(want), [], [], {"": 0}                   # feet: every different text below the lists, once
    full = str(ROOT / path)
    doc, pdf = pymupdf.open(full), pdfium.PdfDocument(full)
    if layout == "table":
        head, width = grid.find_header(doc)
        for n in want:
            got = grid.read(doc, n, head, width)
            rows += got
            have = printed(pdf, n, (0, 0, 0, 0), 0)["phone"]
            mine = Counter(v for r in got for _, v, _ in r["seen"])
            checks.append({"page": n, "layout": layout, "kind": "list" if have else "other", "rows": len(got), "printed": {"phone": sum(have.values())},
                           "missed": {"phone": sum((have - mine).values())}, "extra": {"phone": sum((mine - have).values())}, "unplaced": 0})
            beat(n)
    else:
        for first, last in runs_of(want):
            start, got, have_read = max(1, first - 1), [], {}
            while True:                                  # step back until the first row on our pages has its name
                nums = range(start, min(len(doc), last + 2) + 1)
                for n in nums:
                    if n not in have_read:
                        have_read[n] = reader.read(doc, n, layout)
                        beat(n)
                stream = [have_read[n] for n in nums]
                got, orphans = records.rows_from(stream, headings_before(doc, layout, start, known, beat) if start > 1 and not per_doc else None)
                named = not any(first <= p <= last for p, _ in orphans)
                if start == 1 or named or first - start >= 64 or stream[0].kind != "list":
                    break
                start = max(1, first - 2 * (first - start) - 1)
            seen = defaultdict(lambda: defaultdict(Counter))
            for r in got:
                for kind, value, page in r["seen"]:
                    seen[page]["zip" if kind == "zip_extra" else kind][value[:5] if kind.startswith("zip") else value] += 1
            for p in stream:
                if p.num not in wanted or not first <= p.num <= last:
                    continue
                mine = [r for r in got if r["page"] == p.num]
                shop = grid.vendors(doc, p.num) if not any(r["npi"] for r in mine) else []
                if len(shop) >= grid.VENDORS["recognize"]["at_least"]:
                    mine, p.layout, p.kind, p.body = shop, "vendors", "list", (0, 0, doc[p.num - 1].rect.width, doc[p.num - 1].rect.height)
                    seen[p.num] = {"phone": Counter(v for r in shop for _, v, _ in r["seen"]), "npi": Counter(), "zip": Counter(), "pid": Counter()}
                    orphans = [(q, t) for q, t in orphans if q != p.num]
                rows += mine
                have = printed(pdf, p.num, p.body, doc[p.num - 1].rect.height) if p.kind != "index" else {k: Counter() for k in ("npi", "zip", "phone")}
                have["pid"] = printed_ids(pdf, p.num, p.body, doc[p.num - 1].rect.height) if p.kind == "list" else Counter()
                got_here = seen[p.num]
                if p.kind == "other" and not have["npi"] and sum(have["zip"].values()) <= 2 and (CONTACT.search(doc[p.num - 1].get_text()) or reader.SAMPLE.search(" ".join(doc[p.num - 1].get_text().split()))):
                    p.kind, have = "contact", {k: Counter() for k in have}          # the plan's own phone numbers, no providers
                degree = specs.SPECS.get(p.layout, {}).get("count_names_by_degree")
                if degree and p.kind == "list":
                    have["name"] = printed_names(pdf, p.num, degree)
                    got_here["name"] = Counter(plain(re.split(rf",? (?:{degree})\b", r["name"])[0]) for r in mine if not r["more_address"] and re.search(rf"\b(?:{degree})\b", r["name"]))
                checks.append({"page": p.num, "layout": p.layout or layout, "kind": p.kind, "rows": len(mine),
                               "printed": {k: sum(v.values()) for k, v in have.items()},
                               "missed": {k: sum((v - got_here[k]).values()) for k, v in have.items()},
                               "extra": {k: sum((got_here[k] - v).values()) for k, v in have.items() if k not in ("pid", "name")},
                               "foot": feet.setdefault(p.foot, len(feet)), "unplaced": sum(1 for r in mine if r["fields"].get("unplaced")),
                               "orphans": [t for q, t in orphans if q == p.num][:5]})
                beat(p.num)
    f = file_of(run, path)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    with gzip.open(tmp, "wt") as h:
        json.dump({"path": path, "layout": layout, "rows": rows, "checks": checks, "feet": list(feet)}, h)
    tmp.replace(f)
    return {"path": path, "pages": len(want), "rows": len(rows)}


def repair_document(run: str, path: str, layout: str, beat=lambda *_: None) -> dict:
    """After a fix in the readers: read again the pages where something was missed or a row failed a check, and the front and back pages.

    The other pages keep their rows. The file is replaced at the end, so a reader of the folder never sees half a document."""
    f = file_of(run, path)
    with gzip.open(f, "rt") as h:
        old = json.load(h)
    pages = documents()[path]
    doubt = {c["page"] for c in old["checks"] if any(c["missed"].values()) or any(LOST_NAME.search(o) for o in c.get("orphans", []))}
    doubt |= {r["page"] for r in old["rows"] if row_problems(r)}
    doubt |= {n for n in pages if n <= 75 or n > pages[-1] - 12}
    again = sorted(n for n in doubt if n in set(pages))
    part = run + ".part"
    read_document(part, path, layout, 0, beat, again)
    with gzip.open(file_of(part, path), "rt") as h:
        new = json.load(h)
    file_of(part, path).unlink()
    redone = set(again)
    by_page = defaultdict(list)
    for r in old["rows"]:
        if r["page"] not in redone:
            by_page[r["page"]].append(r)
    for r in new["rows"]:
        by_page[r["page"]].append(r)
    rows, before = [], None
    for n in sorted(by_page):
        for r in by_page[n]:
            if n in redone and before and not r["specialty"] and before["section"] == r["section"]:      # its heading stands on an earlier page
                r["specialty"] = before["specialty"]
            rows.append(r)
            before = r
    checks = sorted([c for c in old["checks"] if c["page"] not in redone] + new["checks"], key=lambda c: c["page"])
    tmp = f.with_suffix(".tmp")
    with gzip.open(tmp, "wt") as h:
        json.dump({"path": path, "layout": layout, "rows": rows, "checks": checks}, h)
    tmp.replace(f)
    return {"path": path, "pages": len(again), "rows": len(rows)}


# ---------------------------------------------------------------- step 3: check
def luhn(npi: str) -> bool:
    """The check digit every NPI carries (with the fixed prefix 80840)."""
    total = 24
    for i, ch in enumerate(reversed(npi)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


NAME_AND_MORE = re.compile(r"\.{5}|, \((?:M|F|X|U|N|NB)\)(?!,? *B?$)")      # a contents line, or a group behind "(F), B"
LOST_NAME = re.compile(r"\((?:M|F|X|U|N|NB)\)|, (?:MD|DO|NP|PA|DDS|DMD|MA|RN|LCSW)\b")


SECTION_ODD = re.compile(r"\b(?:DDS|DMD|MD|DO|OD|NP)\b|[\u2600-\u27bf\ue000-\uf8ff]|\d{3}-\d{4}")     # a person, a symbol or a phone number in a heading
LABEL_INSIDE = re.compile(r"Provider ID|Provider #|\bNPI\b|Group Name|Phone:|Web address|State License")


def row_problems(r: dict) -> list[str]:
    """What can be seen on the row alone."""
    bad = ["no name"] if not r["name"] else []
    bad += [f"a label inside the {k}" for k in ("name", "group", "address") if LABEL_INSIDE.search(r[k])]
    if SECTION_ODD.search(r["section"]):
        bad.append("a person or symbol inside the section heading")
    if not re.fullmatch(r"[A-Z0-9\-]*", r["provider_id"]) or r["phone"] and not r.get("misprint") and not grid.PHONE.fullmatch(r["phone"]):
        bad.append("odd provider ID or phone")
    bad += [f"odd {k} address" for k in ("web", "email") if odd_web(r["fields"].get(k, ""))]
    if NAME_AND_MORE.search(r["name"]):
        bad.append("more than a name in the name")
    if r.get("extra_city") or r.get("more_npis"):
        bad.append("two providers in one row")
    if len(r["name"]) > 120 or r["fields"].get("unplaced"):
        bad.append("text in no field")
    return bad


def odd_web(v: str) -> bool:
    """A web or email address with a space in it, or without a dot."""
    return v.lower() not in WEB_WORDS and any("." not in w for w in v.split())


WEB_WORDS = {"prefer not to display", "no website address", "no website", "not available", "not available/unknown", "n/a", "none"}


def key_name(n: str) -> set:
    return {w for w in re.findall(r"[a-z]{3,}", n.lower())}


def load(run: str, only: list[str] | None = None):
    """The documents in `only`; without it, every file in the folder."""
    files = sorted((OUT / run / "rows").glob("*.json.gz")) if only is None else sorted(file_of(run, p) for p in only)
    for f in files:
        with gzip.open(f, "rt") as h:
            yield json.load(h)


def norm(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
    short = {"street": "st", "avenue": "ave", "road": "rd", "drive": "dr", "boulevard": "blvd", "suite": "ste", "parkway": "pkwy", "highway": "hwy", "lane": "ln"}
    return " ".join(short.get(w, w) for w in s.split())


def same_provider(r: dict) -> str:
    """Rows with the same key are the same provider at the same address."""
    who = r["npi"] or (r["provider_id"][:9] and "p" + r["provider_id"][:9]) or ""
    return "|".join((who, norm(r["name"].split(" (")[0]), norm(r["address"] or r["phone"]), r["zip"][:5]))


def check_run(run: str, layouts: list[dict], only: list[str] | None = None) -> dict:
    """Judge every row and page; write providers.db and report.json. Returns the report.

    only: the documents read in this run, so that files left by an earlier run with the same name don't count."""
    names, cities = defaultdict(Counter), defaultdict(Counter)
    for d in load(run, only):                     # twice through the files, one document in memory at a time
        for r in d["rows"]:
            if r["npi"]:
                for w in key_name(r["name"]):
                    names[r["npi"]][w] += 1
                names[r["npi"]]["#"] += 1
            if r["zip"]:
                cities[r["zip"][:5]][r["city"].title()] += 1
    db_file = OUT / run / "providers.db"
    db_file.unlink(missing_ok=True)
    db = sqlite3.connect(db_file)
    cols = ("name", "group", "npi", "provider_id", "license", "specialty", "section", "county", "address", "city", "state", "zip", "phone", "codes", "notes",
            "accepting", "more_address", "county_from")
    db.execute("create table rows(id integer primary key, path text, page int, col int, y real, layout text, " + ", ".join(f'"{c}" text' for c in cols) + ", fields text, problems text, printed_wrong text, same text)")
    db.execute("create table pages(path text, page int, layout text, kind text, rows int, printed text, missed text, extra text, problems text, foot int)")
    db.execute("create table feet(path text, foot int, text text)")
    stat = defaultdict(Counter)
    for d in load(run, only):
        S = stat[d["layout"]]
        S["documents"] += 1
        prints_npi = any(c["printed"].get("npi") for c in d["checks"])
        table_cols = {k for r in d["rows"] for k in ("address", "zip") if r[k]} if d["layout"] == "table" else {"address", "zip"}
        page_rows = defaultdict(list)
        page_missed, page_extra = {c["page"]: c["missed"] for c in d["checks"]}, {c["page"]: c["extra"] for c in d["checks"]}
        db.executemany("insert into feet values(?,?,?)", [(d["path"], i, t) for i, t in enumerate(d.get("feet", []))])
        for r in d["rows"]:
            last = r["address"].split()
            for k in (1, 2):                              # "Fuquay / Varina, NC": the city was cut by the line end
                if len(last) > k and not re.search(r"\d", " ".join(last[-k:])):
                    whole = (" ".join(last[-k:]) + " " + r["city"]).title()
                    if cities[r["zip"][:5]].get(whole):
                        r["address"], r["city"] = " ".join(last[:-k]), whole
                        S["city_mended"] += 1
                        break
            # Some providers are printed without NPI, phone or address. That is only an error if the page check says one was missed.
            missed = page_missed.get(r["page"], {})
            bad, must, wrong = row_problems(r), specs.required(r["layout"]), []          # wrong: read as printed, but the PDF itself has an impossible value
            if r.get("misprint"):
                wrong.append(r["misprint"])
            if not r["zip"] and not missed.get("zip"):
                S["printed_without_address"] += 1
            else:
                bad += [f"no {k}" for k in ("address", "zip") if k in must and not r[k] and k in table_cols]
            for k in ("phone", "npi"):
                if not r[k] and (k == "phone" or prints_npi):
                    if missed.get(k) and k in must:             # for national vendors "See website" can stand where the phone would be
                        bad.append(f"no {k}")
                    else:
                        S[f"printed_without_{k}"] += 1
            if r["npi"]:
                if not luhn(r["npi"]):
                    if missed.get("npi") or page_extra.get(r["page"], {}).get("npi"):
                        bad.append("npi fails its check digit")
                    else:                                       # the second reader finds the same number on the page
                        wrong.append("npi")
                seen, words = names[r["npi"]], key_name(r["name"])
                if seen["#"] >= 2 and words and not any(seen[w] > 1 for w in words):
                    bad.append("name differs from other rows with this npi")
                S["npi_seen_again"] += seen["#"] >= 2
            for b in bad:
                S["row: " + b] += 1
            S["rows"] += 1
            S["rows_right"] += not bad
            for w in wrong:
                S["printed_wrong_" + w] += 1
            page_rows[r["page"]].append(bad)
            db.execute(f"insert into rows values(null,?,?,?,?,?,{','.join('?' * len(cols))},?,?,?,?)",
                       (d["path"], r["page"], r["col"], r["y"], r["layout"], *(str(r.get(c, "")) for c in cols), json.dumps(r["fields"], ensure_ascii=False), "; ".join(bad), "; ".join(wrong), same_provider(r)))
        for c in d["checks"]:
            S["pages"] += 1
            S["pages_" + c["kind"]] += 1
            bad = [f"missed {k}" for k, v in c["missed"].items() if v] + [f"extra {k}" for k, v in c["extra"].items() if v]
            only_names = not c["rows"] and not any(c["printed"].values())           # lists by language at the end of the California directories: names, no details
            if c["kind"] == "list" and not only_names and any(LOST_NAME.search(o) for o in c.get("orphans", [])):
                bad.append("a name without its provider")
                S["pages_with_a_lost_name"] += 1
            if any(page_rows[c["page"]]):
                bad.append("a row has a problem")
            m = c["missed"]                               # providers printed on the page but not read, and pages where nothing was read
            lost = max(m.get("npi", 0), m.get("zip", 0)) if c["printed"].get("npi") or c["printed"].get("zip") else m.get("phone", 0)
            S["providers_missed"] += lost
            S["pages_nothing_read"] += bool(lost and not c["rows"])
            if any(c["printed"].values()) or c["rows"]:
                S["pages_with_providers"] += 1
                S["pages_right"] += not bad
            for k, v in c["printed"].items():
                S["printed_" + k] += v
                S["missed_" + k] += c["missed"][k]
                S["extra_" + k] += c["extra"].get(k, 0)
            db.execute("insert into pages values(?,?,?,?,?,?,?,?,?,?)", (d["path"], c["page"], c["layout"], c["kind"], c["rows"], json.dumps(c["printed"]),
                                                                    json.dumps(c["missed"]), json.dumps(c["extra"]), "; ".join(bad), c.get("foot", 0)))
    db.execute("create index i1 on rows(npi)")
    db.execute("create index i2 on rows(same)")
    db.commit()
    db.close()
    total = defaultdict(lambda: [0, 0])
    for g in layouts:
        total[g["layout"]][0] += 1
        total[g["layout"]][1] += g["pages"]
    report = {"run": run, "layouts": {k: {"all_documents": total[k][0], "all_pages": total[k][1], **dict(sorted(stat[k].items()))} for k in sorted(total, key=lambda k: -total[k][1])}}
    (OUT / run / "report.json").write_text(json.dumps(report, indent=1))
    return report


# ---------------------------------------------------------------- step 5: merge
def merge_run(run: str) -> dict:
    """One provider at one address = one record. Every source document and page is kept in `sources`. Rows with a problem stay out."""
    db = sqlite3.connect(OUT / run / "providers.db")
    db.row_factory = sqlite3.Row
    db.executescript("drop table if exists providers; drop table if exists sources; create table providers(id integer primary key, name text, npi text, provider_ids text,"
                     " groups text, specialties text, address text, city text, state text, zip text, phone text, times_printed int, documents int);"
                     "create table sources(provider int, row int, path text, page int)")
    for i, (_, same) in enumerate(groupby(db.execute("select * from rows where problems='' order by same"), key=lambda r: r["same"]), 1):
        rs = list(same)
        most = lambda k: Counter(r[k] for r in rs if r[k]).most_common(1)[0][0] if any(r[k] for r in rs) else ""  # noqa: E731
        many = lambda k: "; ".join(sorted({r[k] for r in rs if r[k]}))  # noqa: E731
        db.execute("insert into providers values(?,?,?,?,?,?,?,?,?,?,?,?,?)", (i, most("name"), most("npi"), many("provider_id"), many("group"), many("specialty"),
                   most("address"), most("city"), most("state"), most("zip"), most("phone"), len(rs), len({r["path"] for r in rs})))
        db.executemany("insert into sources values(?,?,?,?)", [(i, r["id"], r["path"], r["page"]) for r in rs])
    db.commit()
    n = db.execute("select count(*), sum(times_printed), sum(documents>1) from providers").fetchone()
    out = {"rows_in": n[1] or 0, "records": n[0], "in_several_documents": n[2] or 0}
    (OUT / run / "merge.json").write_text(json.dumps(out))
    return out
