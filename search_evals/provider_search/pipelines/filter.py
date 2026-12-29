"""Exact filter for lists and counts. Counts are providers, not listings: one NPI counts once, however often it is printed."""
from __future__ import annotations

import re
import sqlite3

from provider_search.data import digits, name_key, plain, specialty_key
from provider_search.pipelines.distance import within

# The same test, written for a search that starts from the specialty, and for one that already has few entries (up to 100 times faster there).
IN = "id in (select record from specialties where specialty=?)"
EXISTS = "exists (select 1 from specialties where specialty=? and record=records.id)"
FIELDS = ("npi", "phone", "name", "specialty", "city", "state", "zip", "accepting", "language", "near_zip", "miles")


def spoken(printed: str | None) -> tuple[list[str], list[str]]:
    """'Provider: Greek Staff: Spanish' -> what the provider speaks, what only the staff or an interpreter speaks. Without a label it is the provider."""
    text = printed or ""
    parts = re.split(r"(Provider|Staff|Interpreter):", text)
    own, others = [parts[0]] if len(parts) == 1 else [], []
    for label, names in zip(parts[1::2], parts[2::2]):
        (own if label == "Provider" else others).append(names)
    split = lambda xs: list(dict.fromkeys(n.strip() for x in xs for n in re.split(r"[,;]", x) if n.strip()))  # noqa: E731
    return split(own), [n for n in split(others) if n not in split(own)]


def speaks(printed: str | None, language: str) -> bool:
    return any(plain(language) in plain(n).split() or plain(language) == plain(n) for n in spoken(printed)[0])


def run(con: sqlite3.Connection, fields: dict, limit: int = 50, fits=None) -> dict:
    """fields: any of FIELDS. accepting: 'yes' or 'no'. language: spoken by the provider, not only by the staff. near_zip and miles go together. -> total (all providers that match) and the first `limit` of them with their offices."""
    unknown = set(fields) - set(FIELDS)
    if unknown or not (fields or fits):
        raise ValueError(f"unknown fields: {sorted(unknown)}; use {', '.join(FIELDS)}" if unknown else "give at least one field")
    if ("near_zip" in fields) != ("miles" in fields):
        raise ValueError("near_zip and miles go together")
    near = within(fields["near_zip"], float(fields["miles"])) if "near_zip" in fields else {}
    if "language" in fields:
        con.create_function("speaks", 2, speaks, deterministic=True)
    where, values = [], []
    for k, v in sorted(fields.items(), key=lambda x: x[0] == "language"):      # the slow test last
        if k == "miles":
            continue
        if k == "near_zip":
            where.append(f"substr(zip,1,5) in ({','.join('?' * len(near))})")
            values += sorted(near)
        elif k == "specialty":
            where.append(IN)
            values.append(specialty_key(v))                 # one of the names in the table specialties, see `names_like`
        elif k == "language":
            where.append("speaks(languages, ?)")
            values.append(v)
        elif k == "phone":
            where.append("id in (select record from phones where phone=?)")
            values.append(digits(v))
        else:
            column, value = {"name": ("name_key", name_key(v)), "city": ("city_key", plain(v)), "state": ("state", v.upper()), "zip": ("zip", v)}.get(k, (k, v))
            where.append("substr(zip,1,5)=?" if k == "zip" else f"{column}=?")
            values.append(value)
    if fits:                                     # a test from a joined source, see sources.py: entry number -> bool
        con.create_function("fits", 1, lambda i: bool(fits(i)))
        where.append("fits(id)")
    each = " and ".join(where).replace(IN, EXISTS)
    test = each if fields.keys() & {"npi", "name", "city", "zip", "phone"} else " and ".join(where)
    total = con.execute(f"select count(distinct provider) from records where {test}", values).fetchone()[0]
    # Without a printed NPI, each office of a person is an entry of its own: the true number is between `at_least` and `total`.
    names = con.execute(f"select count(distinct name_key) from records where npi='' and {test}", values).fetchone()[0]
    with_npi = con.execute(f"select count(distinct provider) from records where npi<>'' and {test}", values).fetchone()[0]
    keys = [r[0] for r in con.execute(f"select provider from records where {test} group by provider order by min(name_key), provider{'' if near else ' limit ?'}", (*values, *([] if near else [limit])))]
    if near:                                     # nearest first
        closest = {p: min(near[z] for z in zips.split(",")) for p, zips in con.execute(f"select provider, group_concat(distinct substr(zip,1,5)) from records where {test} group by provider", values)}
        keys = sorted(keys, key=closest.get)[:limit]
    out = []
    for key in keys:
        rs = con.execute(f"select * from records where provider=? and {each} order by id", (key, *values)).fetchall()
        out.append({"npi": rs[0]["npi"], "name": rs[0]["name"], "specialty": rs[0]["specialty"],
                    "offices": [{"record": r["id"], "address": r["address"], "city": r["city"], "state": r["state"], "zip": r["zip"], "phones": r["phones"].split(),
                                 "accepting": r["accepting"] or "not printed", "languages": r["languages"], **({"miles": round(near[r["zip"][:5]], 1)} if near else {})} for r in rs]})
    return {"total": total, "no_npi": total - with_npi, "at_least": with_npi + names if names else total, "shown": len(out), "providers": out}


def names_like(con: sqlite3.Connection, text: str, limit: int = 20) -> list[tuple[str, int]]:
    """Specialty names that hold all the words of `text`, most frequent first: the filter needs the exact name."""
    words = plain(text).split()
    test = " and ".join("specialty like ?" for _ in words) or "1"
    return [tuple(r) for r in con.execute(f"select specialty, count(*) n from specialties where {test} group by 1 order by n desc limit ?", (*(f"%{w}%" for w in words), limit))]
