"""Data that can be joined to the entries, one source at a time. Each is a setting of the agent's loop (agent_run.py), so the evals decide which stay.

'printed' sources are columns of the directories themselves that the search doesn't use yet: hospitals, hours, ages. Each value keeps the page that prints it.
'outside' sources come from somewhere else. Rules for them: the entries are never changed; a value names its source and date; if the directory prints something else, both are shown;
a join that isn't certain gives nothing.   bin/py search_evals/build_sources.py writes the printed ones."""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from functools import lru_cache

from provider_search.data import index_path, person, plain, read_only


@dataclass(frozen=True)
class Source:
    kind: str                 # printed or outside
    name: str                 # as the answer should call it
    date: str = ""
    license: str = ""
    join: str = "entry"


SOURCES = {"distance": Source("outside", "U.S. Census ZIP code areas", "2025", "public domain", "ZIP code"),
           "hospitals": Source("printed", "hospital affiliations in the directories"),
           "hours": Source("printed", "office hours in the directories"),
           "ages": Source("printed", "ages treated in the directories")}
PRINTED = tuple(k for k, s in SOURCES.items() if s.kind == "printed")


def label(key: str) -> str:
    s = SOURCES[key]
    return f"{s.name}, {s.date}" if s.date else s.name


def join(printed: str, outside: str | None, name_here: str, name_there: str, source: Source) -> dict:
    """One value from outside for one entry, found by NPI. The names must agree too, because a wrongly printed NPI belongs to somebody else.

    -> status: printed (nothing to add), same, added, conflict (both are shown), doubtful (nothing is given)."""
    a, b = person(name_here), person(name_there)
    certain = a == b if a and b else plain(name_here) == plain(name_there) != ""
    if not outside or not certain:
        return {"status": "printed" if printed else "doubtful" if outside else "nothing", "value": printed, "from": "directory" if printed else None}
    where = f"{source.name}, {source.date}"
    if not printed:
        return {"status": "added", "value": outside, "from": where}
    if plain(printed) == plain(outside):
        return {"status": "same", "value": printed, "from": "directory"}
    return {"status": "conflict", "value": printed, "from": "directory", "other": outside, "other_from": where}


def path():
    return index_path().with_name(index_path().stem + "-printed.db")


@lru_cache(maxsize=16)
def _open(_thread: int) -> sqlite3.Connection:
    if not path().exists():
        raise FileNotFoundError("build it first: bin/py search_evals/build_sources.py")
    return read_only(path())


def connection() -> sqlite3.Connection:
    import threading
    return _open(threading.get_ident())


def printed(record: int, keys: tuple[str, ...]) -> list[dict]:
    """[{key, value, path, page}] that the directories print for one entry."""
    return [dict(r) for r in connection().execute(f"select key, value, path, page from details where record=? and key in ({','.join('?' * len(keys))}) order by key, value", (record, *keys))]


def pieces(text: str) -> list[str]:
    return [w for part in text.split(",") if (w := plain(part))]


def cut(text: str, atoms: set[str]) -> list[str] | None:
    """The hospitals in a printed list. Often nothing separates them: 'Duke Raleigh Hospital Duke University Hospital'. None if the words can't all be explained by known names."""
    out = []
    for part in pieces(text):
        ws = part.split()
        best: list = [[]] + [None] * len(ws)             # the fewest names for the first n words
        for n in range(1, len(ws) + 1):
            for k in range(max(0, n - 12), n):
                if best[k] is not None and (w := " ".join(ws[k:n])) in atoms and (best[n] is None or len(best[k]) + 1 < len(best[n])):
                    best[n] = [*best[k], w]
        if best[-1] is None:
            return None
        out += best[-1]
    return out


def atoms_of(texts: dict[str, int], often: int = 5) -> tuple[set[str], dict[str, str]]:
    """Names printed alone, on at least `often` entries, that aren't two known names in a row."""
    times, shown = {}, {}
    for text, n in texts.items():
        for raw in text.split(","):
            if w := plain(raw):
                times[w] = times.get(w, 0) + n
                shown.setdefault(w, raw.strip())
    atoms: set[str] = set()
    for w in sorted((w for w, n in times.items() if n >= often and 2 <= len(w.split()) <= 12), key=lambda w: (len(w.split()), w)):
        ws = w.split()
        holds = any(" ".join(ws[i:j]) in atoms for i in range(len(ws)) for j in range(i + 2, len(ws) + 1))
        if cut(w, atoms) is None and not (holds and len(ws) > 6):       # long and with a known name inside: rather several hospitals in a row
            atoms.add(w)
    return atoms, shown


def hospital_names(text: str, limit: int = 20) -> list[str]:
    """[the name itself] if it is known, otherwise the known names that hold all its words."""
    w = plain(text)
    if not w:
        return []
    con = connection()
    if r := con.execute("select words from hospitals where words=?", (w,)).fetchone():
        return [r[0]]
    test = " and ".join("' ' || words || ' ' like ?" for _ in w.split())
    return [r[0] for r in con.execute(f"select words from hospitals where {test} order by length(words) limit ?", (*(f"% {x} %" for x in w.split()), limit))]


def at_hospital(words: str) -> dict[int, tuple[str, int]]:
    """{entry: (path, page)} for one known hospital."""
    return {r["record"]: (r["path"], r["page"]) for r in connection().execute("select record, path, page from at where hospital=?", (words,))}


DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SHORT = {"m": 0, "mo": 0, "mon": 0, "t": 1, "tu": 1, "tue": 1, "w": 2, "we": 2, "wed": 2, "th": 3, "thu": 3, "f": 4, "fr": 4, "fri": 4, "sa": 5, "sat": 5, "su": 6, "sun": 6}
CLOCK = r"(\d{1,2}):(\d{2})\s*([AaPp])\.?[Mm]\.?"
HOURS = re.compile(r"([A-Za-z]{1,3}(?:\s*[-,&]\s*[A-Za-z]{1,3})*)\s*[-:]?\s*" + CLOCK + r"\s*[-\u2013]\s*" + CLOCK)


def open_days(printed: str) -> set[int] | None:
    """Weekdays (Monday is 0) with real opening times. '12:00 AM - 12:00 AM' stands for no hours. None if a part of the text can't be read."""
    out, left = set(), HOURS.sub(" ", printed)
    if re.search(r"[A-Za-z0-9]", left) or not HOURS.search(printed):
        return None
    for m in HOURS.finditer(printed):
        days: list[int] = []
        for part in re.split(r"\s*[,&]\s*", m.group(1).lower()):
            ends = [SHORT.get(x.strip()) for x in part.split("-")]
            if None in ends or len(ends) > 2:
                return None
            days += [ends[0]] if len(ends) == 1 else [(ends[0] + i) % 7 for i in range((ends[1] - ends[0]) % 7 + 1)]
        if m.groups()[1:4] != m.groups()[4:7]:
            out |= set(days)
    return out


def sees_age(printed: str, age: int) -> bool | None:
    m = re.fullmatch(r"(\d{1,3})\s*-\s*(\d{1,3})", printed.strip())
    return int(m.group(1)) <= age <= int(m.group(2)) if m else None


def fits(record: int, day: int | None = None, age: int | None = None) -> list[dict]:
    """The printed values that say yes to every condition; [] if one isn't printed, can't be read, or says no. When directories disagree, one yes is enough and all are shown."""
    out = []
    for key, test in (("hours", day is not None and (lambda v: day in (open_days(v) or ()))), ("ages", age is not None and (lambda v: sees_age(v, age)))):
        if test:
            values = printed(record, (key,))
            if not any(test(v["value"]) for v in values):
                return []
            out += values
    return out
