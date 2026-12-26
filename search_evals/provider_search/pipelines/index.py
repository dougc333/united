"""One searchable entry per provider and address, from the printed rows that pass every check."""
from __future__ import annotations

import heapq
import os
import re
import sqlite3
import time
from collections import Counter
from itertools import groupby
from pathlib import Path

from provider_search.data import address_key, name_key, phones_in, plain, read_only, specialty_key

SCHEMA = """
create table records(id integer primary key, provider text, npi text, name text, name_key text, specialty text, address text, city text, city_key text,
                     state text, zip text, phones text, county text, specialties text, "group" text, languages text, accepting text, footnotes int, printed int, office text);
create table specialties(specialty text, record int);
create table phones(phone text, record int);
create table sources(record int, document int, page int);
create table documents(id integer primary key, path text);
create table doubtful(state text, city_key text, specialty text, primary key(state, city_key, specialty)) without rowid;
create table unsafe_specialties(specialty text primary key, why text);
create table meta(key text primary key, value text);
create virtual table entries using fts5(name, specialty, place, numbers, other, content='', tokenize='unicode61 remove_diacritics 2');
"""
AFTER = """
create index r_npi on records(npi); create index r_place on records(state, city_key); create index r_name on records(name_key); create index r_provider on records(provider);
create index s_specialty on specialties(specialty, record); create index p_phone on phones(phone); create index s_record on sources(record, document, page);
create virtual table words using fts5vocab(entries, 'row');
insert into entries(entries) values('optimize');
"""
OPEN = {"accepting new patients"}
CLOSED = {"does not accept new patients", "not accepting new patients", "accepting existing patients only", "accepting existing patients"}


def accepting(texts: set[str]) -> str:
    """'yes', 'no', 'mixed' when the directories disagree, '' when none of them says it."""
    said = {plain(t) for t in texts}
    return {(True, False): "yes", (False, True): "no", (True, True): "mixed"}.get((bool(said & OPEN), bool(said & CLOSED)), "")


def rows_of(path: Path):
    return read_only(path).execute(
        'select same, path, page, name, npi, provider_id, "group", specialty, county, address, city, state, zip, phone, notes, accepting,'
        " json_extract(fields, '$.languages') languages from rows where problems='' order by same")


def specialty_names(pairs: list[tuple[str, int]]) -> tuple[dict[str, str], dict[str, set[str]]]:
    """pairs: printed specialty and how often. -> (every specialty key and the form to use, tails and the specialties they are cut from).

    Some directories print 'Cardiovascular Disea se': same letters, other spaces, so the most frequent form is used.
    Some headings lost their first line, so that only the end of the Spanish name is left: 'Interna' instead of 'Internal Medicine / Medicina Interna'."""
    counts, forms, spanish = Counter(), {}, {}
    for text, n in pairs:
        counts[specialty_key(text)] += n
        parts = re.split(r"\s/\s", text, maxsplit=1)
        if len(parts) == 2:
            words = plain(parts[1]).split()
            for i in range(len(words)):
                spanish.setdefault(" ".join(words[i:]), set()).add(specialty_key(text))
    best: dict[str, str] = {}
    for key, _ in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
        forms[key] = best.setdefault(key.replace(" ", ""), key)
    tails = {k: {forms[s] for s in spanish[k]} - {k} for k in counts if k in spanish}
    tails = {k: v for k, v in tails.items() if v and counts[k] * 5 < max(counts[s] for s in v)}      # 'Surgery' and 'Nurse Practitioner' are whole names
    return forms, tails


def doubtful_lists(path: Path, forms: dict[str, str], tails: dict[str, set[str]]) -> set[tuple[str, str, str]]:
    """(state, city, specialty) where a list may be incomplete: a row there has a problem or a cut specialty, or a page that prints it, or a page
    next to that one, missed something."""
    con = read_only(path)
    con.execute("create temp table bad(path text, page int)")
    con.execute("insert into bad select path, page + d from pages, (select -1 d union select 0 union select 1) where problems<>''"
                " or (missed<>'' and exists(select 1 from json_each(missed) where value>0)) or (kind='list' and rows=0)")
    con.execute("create index temp.b on bad(path, page)")
    out = set()
    for r in con.execute("select distinct state, city, specialty from rows where problems<>'' or (path, page) in (select path, page from bad)"):
        out.add((r["state"], plain(r["city"]), forms[specialty_key(r["specialty"])]))
    cut = [r[0] for r in con.execute("select distinct specialty from rows") if specialty_key(r[0]) in tails]
    for r in con.execute(f"select distinct state, city, specialty from rows where specialty in ({','.join('?' * len(cut))})", cut):
        out.update((r["state"], plain(r["city"]), s) for s in tails[specialty_key(r["specialty"])])
    return out


def build_index(sources: list[Path], out: Path) -> dict:
    """Written next to `out` first and renamed at the end, so that a half-built index is never used."""
    start, part = time.time(), out.with_suffix(".part")
    part.unlink(missing_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    before = [p.stat().st_mtime_ns for p in sources]
    db = sqlite3.connect(part)
    db.executescript("pragma journal_mode=off; pragma synchronous=off;" + SCHEMA)
    pairs = Counter()
    for p in sources:
        for text, count in read_only(p).execute("select specialty, count(*) from rows group by 1"):
            pairs[text] += count
    forms, tails = specialty_names(list(pairs.items()))
    documents: dict[str, int] = {}
    n = printed = 0
    for same, group in groupby(heapq.merge(*map(rows_of, sources), key=lambda r: r["same"]), key=lambda r: r["same"]):
        rs, n = list(group), n + 1
        printed += len(rs)

        def most(k: str) -> str:
            return max(Counter(r[k] for r in rs if r[k]).items(), key=lambda x: (x[1], x[0]), default=("", 0))[0]

        def every(k: str) -> list[str]:
            return sorted({r[k] for r in rs if r[k]})

        npi, name, city, state = most("npi"), most("name"), most("city"), most("state")
        phones = sorted({p for r in rs for p in phones_in(r["phone"])})
        specialties = sorted({forms[specialty_key(s)] for s in every("specialty")} - {""})
        address, zip_code = most("address"), most("zip")
        db.execute("insert into records values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            n, npi or same, npi, name, name_key(name), "; ".join(every("specialty")), address, city, plain(city), state, zip_code, " ".join(phones),
            "; ".join(every("county")), "; ".join(specialties), "; ".join(every("group")), "; ".join(every("languages")), accepting({r["accepting"] for r in rs}),
            int(any(r["notes"] for r in rs)), len(rs), address_key(address, zip_code)))
        db.execute("insert into entries(rowid, name, specialty, place, numbers, other) values(?,?,?,?,?,?)", (
            n, name, " ".join([*specialties, *(re.split(r"\s/\s", s, maxsplit=1)[-1] for s in every("specialty") if " / " in s)]), f"{address} {city} {state} {zip_code} {' '.join(every('county'))}",
            " ".join([npi, *phones, *every("provider_id")]), " ".join([*every("group"), *every("languages")])))
        db.executemany("insert into specialties values(?,?)", [(s, n) for s in specialties])
        db.executemany("insert into phones values(?,?)", [(p, n) for p in phones])
        db.executemany("insert into sources values(?,?,?)", sorted({(n, documents.setdefault(r["path"], len(documents) + 1), r["page"]) for r in rs}))
    db.executemany("insert into documents values(?,?)", [(i, p) for p, i in documents.items()])
    lists = set().union(*(doubtful_lists(p, forms, tails) for p in sources))
    db.executemany("insert or ignore into doubtful values(?,?,?)", lists)
    db.executemany("insert into unsafe_specialties values(?,?)", [(k, "the end of: " + "; ".join(sorted(v))) for k, v in tails.items()])
    db.executescript(AFTER)
    if before != [p.stat().st_mtime_ns for p in sources]:
        raise RuntimeError("the provider data changed while the index was being built; run it again")
    providers = db.execute("select count(distinct provider), count(distinct nullif(npi, '')) from records").fetchone()
    facts = {"rows": printed, "records": n, "providers": providers[0], "npis": providers[1], "documents": len(documents), "doubtful_lists": len(lists), "cut_specialties": len(tails),
             "lists": db.execute("select count(*) from (select distinct state, city_key, s.specialty from records r join specialties s on record=r.id)").fetchone()[0], "seconds": round(time.time() - start)}
    db.executemany("insert into meta values(?,?)", [(k, str(v)) for k, v in facts.items()])
    db.commit()
    db.close()
    os.replace(part, out)
    return facts
