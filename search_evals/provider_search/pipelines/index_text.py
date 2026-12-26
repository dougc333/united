"""Other texts for the BM25 index. BM25 and the printed entries stay the same; only what is written into the search table changes (the idea of AutoIndex).

A variant is a small file next to the index with nothing but the search table, with the same entry numbers. Its extra column `extra` is search-only: no tool ever shows it.
bin/py -m provider_search.pipelines.index_text <variant>   builds one, about two minutes"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import sys
from functools import lru_cache
from pathlib import Path

from provider_search.data import HOME, RUNS, index_path, plain, read_only

WORDS = HOME / "index_words.json"
# variant -> which everyday words go into the extra column
VARIANTS = {"same": (), "pdf words": ("pdf",), "pdf and general words": ("pdf", "general knowledge"),
            "words and persons": ("pdf", "general knowledge", "persons"), "words and states": ("pdf", "general knowledge", "states")}
PERSONS = [("ology", "ologist"), ("iatrics", "iatrician"), ("iatry", "iatrist"), ("dentistry", "dentist"), ("surgery", "surgeon"), ("optometry", "optometrist"), ("therapy", "therapist")]
STATES = dict(zip("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split(), "Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|District of Columbia|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming".split("|"), strict=True))


def rules(sources: tuple[str, ...]) -> list[tuple[re.Pattern, str]]:
    return [(re.compile(rf"\b(?:{w['starts']})"), w["words"]) for w in json.loads(WORDS.read_text())["words"] if w["source"] in sources]


def extra(specialties: str, use: list[tuple[re.Pattern, str]]) -> str:
    """'cardiology; pediatrics' -> 'heart child children'"""
    return " ".join(dict.fromkeys(w for s in specialties.split("; ") for pattern, words in use if pattern.search(s) for w in words.split()))


def persons(specialties: str) -> str:
    """'cardiology' -> 'cardiologist', by the endings of the names, for every specialty alike."""
    return " ".join(dict.fromkeys(w[:-len(a)] + b for w in plain(specialties).split() for a, b in PERSONS if w.endswith(a)))


def variant_path(variant: str) -> Path:
    if variant not in VARIANTS:
        raise ValueError(f"no index text {variant!r}. There are: printed, {', '.join(VARIANTS)}")
    text = json.dumps([[p.pattern, w] for p, w in rules(VARIANTS[variant])] + [PERSONS] * ("persons" in VARIANTS[variant]))
    return RUNS / f"{index_path().stem}-text-{hashlib.sha256((variant + text).encode()).hexdigest()[:8]}.db"


def build(variant: str) -> Path:
    out, use = variant_path(variant), rules(VARIANTS[variant])
    part = out.with_suffix(f".{os.getpid()}.part")
    con = sqlite3.connect(part)
    con.execute("create virtual table entries using fts5(name, specialty, place, numbers, other, extra, content='', tokenize='unicode61 remove_diacritics 2')")
    main = read_only(index_path())
    main.execute("create virtual table temp.tokens using fts5vocab('main', 'entries', 'instance')")
    numbers: dict[int, list[tuple[int, str]]] = {}                     # provider ids are only in the search table itself
    for term, doc, offset in main.execute("select term, doc, offset from temp.tokens where col='numbers'"):
        numbers.setdefault(doc, []).append((offset, term))
    rows = main.execute('select id, name, specialty, specialties, address, city, state, zip, county, "group", languages from records order by id')
    con.executemany("insert into entries(rowid, name, specialty, place, numbers, other, extra) values(?,?,?,?,?,?,?)", (
        (r["id"], r["name"], " ".join([r["specialties"], *(re.split(r"\s/\s", s, maxsplit=1)[-1] for s in r["specialty"].split("; ") if " / " in s)]),
         f"{r['address']} {r['city']} {r['state']} {r['zip']} {r['county']}", " ".join(t for _, t in sorted(numbers.get(r["id"], []))), f"{r['group']} {r['languages']}", " ".join([extra(r["specialties"], use), persons(r["specialties"]) if "persons" in VARIANTS[variant] else "", STATES.get(r["state"], "") if "states" in VARIANTS[variant] else ""])) for r in rows))
    con.executescript("create virtual table words using fts5vocab(entries, 'row'); insert into entries(entries) values('optimize');")
    con.commit()
    con.close()
    os.replace(part, out)
    return out


@lru_cache(maxsize=8)
def _open(path: Path, thread: int) -> sqlite3.Connection:
    return read_only(path)


def belongs_to(con: sqlite3.Connection) -> bool:
    """Is this the index that the variants were made from? Entry numbers of another one mean other people."""
    file = con.execute("pragma database_list").fetchone()[2]
    return bool(file) and Path(file).resolve().parent == RUNS and Path(file).name == index_path().name


def variant_connection(variant: str) -> sqlite3.Connection:
    import threading
    path = variant_path(variant)
    if not path.exists():
        raise FileNotFoundError(f"build it first: bin/py -m provider_search.pipelines.index_text '{variant}'")
    return _open(path, threading.get_ident())


if __name__ == "__main__":
    print(build(sys.argv[1]))
