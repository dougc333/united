"""Questions written by code from the directory entries, with answer keys. Practice and test share no provider.

About one fifth of each state's entries, in neighboring ZIP areas, is set aside for the test. A provider with any office there is used only in the test.
The code that draws the questions is held_out/draw.py. It is not in the repository, because it could draw the test questions again.
The key is worked out by going once through all entries, without the filter or the search, so a mistake there can't hide in the key.
"""
from __future__ import annotations

import importlib.util
import random
import sqlite3
from collections import defaultdict

from provider_search.data import HOME, person

# Everyday words. Any one provider of the listed specialties is a right answer.
EVERYDAY = {"heart doctor": ["cardiology", "cardiovascular disease"], "children's doctor": ["pediatrics"], "skin doctor": ["dermatology"],
            "eye doctor": ["ophthalmology", "optometry", "optometrist"], "foot doctor": ["podiatry", "podiatrist"], "kidney doctor": ["nephrology"],
            "cancer doctor": ["hematology oncology", "medical oncology", "oncology"], "ear, nose and throat doctor": ["otolaryngology"], "lung doctor": ["pulmonary disease", "pulmonology"],
            "brain and nerve doctor": ["neurology"], "bone surgeon": ["orthopedic surgery", "orthopaedic surgery"], "stomach doctor": ["gastroenterology"]}


def test_areas(con: sqlite3.Connection, rng: random.Random) -> set[tuple[str, str]]:
    """(state, first 3 digits of the ZIP): one run of neighbors for each state, about a fifth of its entries."""
    states = defaultdict(list)
    for state, area, n in con.execute("select state, substr(zip,1,3), count(*) from records where state<>'' and zip<>'' group by 1, 2 order by 1, 2"):
        states[state].append((area, n))
    chosen = set()
    for state, areas in sorted(states.items()):
        if len(areas) < 4:
            continue
        i, total, got = rng.randrange(len(areas)), sum(n for _, n in areas), 0
        while got < total * 0.2:
            chosen.add((state, areas[i % len(areas)][0]))
            got += areas[i % len(areas)][1]
            i += 1
    return chosen


def spoken(name: str) -> str:
    """'Kim, David, C, MD, M' -> 'David Kim'."""
    if not person(name):
        return name
    parts = name.split(",")
    return f"{parts[1].split()[0]} {parts[0].strip()}"


def matches(where: dict, r: sqlite3.Row) -> bool:
    return (("npi" not in where or r["npi"] == where["npi"]) and ("phone" not in where or where["phone"] in r["phones"].split())
            and ("name_key" not in where or r["name_key"] == where["name_key"]) and ("state" not in where or r["state"] == where["state"])
            and ("city" not in where or r["city_key"] == where["city"]) and ("accepting" not in where or r["accepting"] == where["accepting"])
            and ("specialties" not in where or any(s in where["specialties"] for s in r["specialties"].split("; "))))


def with_keys(con: sqlite3.Connection, questions: list[dict]) -> list[dict]:
    """Goes through all entries once. Each question is looked up by its most exact field, then checked in full."""
    wanted: dict[tuple, list[dict]] = defaultdict(list)
    for q in questions:
        w = q["where"]
        wanted[("npi", w["npi"]) if "npi" in w else ("phone", w["phone"]) if "phone" in w else ("name", w["name_key"]) if "name_key" in w
               else ("place", w["state"], w["city"])].append(q)
        q["key"] = {"providers": {}, "count": 0}
    for r in con.execute("select * from records"):
        names = [("npi", r["npi"]), ("name", r["name_key"]), ("place", r["state"], r["city_key"]), *(("phone", p) for p in r["phones"].split())]
        for q in [q for n in names if n in wanted for q in wanted[n]]:
            if not matches(q["where"], r):
                continue
            p = q["key"]["providers"].setdefault(r["provider"], {"npi": r["npi"], "names": [], "phones": [], "offices": [], "pages": {}})
            for k, new in (("names", [r["name"]]), ("phones", r["phones"].split()), ("offices", [r["office"]])):
                p[k] = sorted({*p[k], *new})
            for path, page in con.execute("select path, page from sources join documents on id=document where record=?", (r["id"],)):
                p["pages"][path] = sorted({*p["pages"].get(path, []), page})
    for q in questions:
        for provider, p in q["key"]["providers"].items():       # the same NPI may be printed with another name elsewhere
            p["names"] = sorted(r[0] for r in con.execute("select distinct name from records where provider=?", (provider,)))
        q["key"]["count"] = len(q["key"]["providers"])
    return questions


DRAW = HOME / "held_out/draw.py"


def make(con: sqlite3.Connection, **options) -> list[dict]:
    """Draws the practice and the test questions, with the private code."""
    if not DRAW.exists():
        raise FileNotFoundError(f"{DRAW} is private: without it no questions can be drawn. The practice questions are in questions/.")
    spec = importlib.util.spec_from_file_location("draw", DRAW)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.make(con, **options)
