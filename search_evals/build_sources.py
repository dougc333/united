"""Writes the printed columns that the search doesn't use yet into runs/<index>-printed.db, with the page of each value.  bin/py search_evals/build_sources.py   (a few minutes)"""
import heapq
import json
import os
import sqlite3
from itertools import groupby

from provider_search.data import SOURCES as FILES, index_path, plain, read_only
from provider_search.pipelines.sources import atoms_of, cut, path

QUERY = "select same, path, page, name, npi, json_extract(fields,'$.hospitals') hospitals, json_extract(fields,'$.hours') hours, coalesce(json_extract(fields,'$.ages'), json_extract(fields,'$.ages_treated')) ages from rows where problems='' order by same"
EMPTY = {"", "n/a", "not available/unknown", "not available", "none", "prefer not to display"}

part = path().with_suffix(f".{os.getpid()}.part")
con = sqlite3.connect(part)
con.execute("create table details(record integer, key text, value text, path text, page integer)")
index, n, wrong = read_only(index_path()), 0, 0
npis = index.execute("select id, npi from records order by id")
for _, group in groupby(heapq.merge(*(read_only(f).execute(QUERY) for f in FILES), key=lambda r: r["same"]), key=lambda r: r["same"]):
    n, seen, rows = n + 1, {}, list(group)               # the same order as in build_index, so the numbers are the same
    record = next(npis)
    wrong += record["id"] != n or (record["npi"] != "" and record["npi"] not in {r["npi"] for r in rows})
    for r in rows:
        for key in ("hospitals", "hours", "ages"):
            value = " ".join((r[key] or "").split())
            if value.lower() not in EMPTY:
                seen.setdefault((key, value), (r["path"], r["page"]))
    con.executemany("insert into details values(?,?,?,?,?)", [(n, k, v, p, page) for (k, v), (p, page) in seen.items()])
if wrong or next(npis, None) is not None:
    raise SystemExit(f"{wrong} entries don't fit the index")
con.execute("create index d_record on details(record, key)")
con.execute("create index d_value on details(value) where key='hospitals'")
texts = dict(con.execute("select value, count(*) from details where key='hospitals' group by value"))
atoms, shown = atoms_of(texts)                          # single hospital names, found from the texts that hold only one
con.execute("create table hospitals(words text primary key, name text)")
con.executemany("insert into hospitals values(?,?)", [(w, shown[w]) for w in sorted(atoms)])
con.execute("create table at(hospital text, record integer, path text, page integer)")
unread = 0
for text, times in texts.items():
    found = cut(text, atoms)
    if found is None:                                   # not certain which hospitals these are: nothing is given
        unread += times
        continue
    con.executemany("insert into at select ?, record, path, page from details where key='hospitals' and value=?", [(w, text) for w in dict.fromkeys(found)])
con.execute("create index a_hospital on at(hospital, record)")
con.execute("create index a_record on at(record)")
print(len(atoms), "hospital names;", unread, "of", sum(texts.values()), "printed lists not read for certain")
con.commit()
print(json.dumps({k: c for k, c in con.execute("select key, count(distinct record) from details group by key")}))
con.close()
os.replace(part, path())
