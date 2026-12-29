"""Practice questions about hospitals, opening hours and ages: printed in the directories, but the search didn't use them.

The keys are read from the printed rows with other code than the tool's (pipelines/sources.py), so a mistake there shows as a wrong answer.
Some questions ask for what is not printed: there the right answer is that the directories don't say."""
from __future__ import annotations

import json
import random
import re
import sqlite3

from provider_search.data import RUNS, SOURCES, person, phones_in, plain, read_only
from provider_search.evals.hard import EXISTS, STATES, WORDS, spoken, test_areas

COUNTS = {"hospital": 12, "opening hours": 12, "ages": 10, "not printed": 12}
ASK = {"hospital": ["Which {s} providers in {p} are listed with {h}?", "I want to be treated at {h}. Which {s} providers in {p} work there?"],
       "day": "Which {s} providers in {p} are open on {d}?", "word day": "I can only go on a {d}. Is there {a} in {p}?", "age": "My child is {n} years old. Which {s} providers in {p} see patients of that age?",
       "one day": "Is {x} in {p} open on {d}?", "one hospital": "Does {x} in {p} work at {h}?", "one age": "Does {x} in {p} see patients who are {n} years old?"}
UNKNOWN = r"\b(not (printed|listed|stated|shown|say|given|known)|(doesn't|don't|does not|do not) (say|show|state|print|list|tell|have|know|include|mention)|unknown|no (information|hours|ages?|hospitals?)|can't (tell|confirm)|cannot (tell|confirm)|unclear)\b"
EMPTY = {"", "n/a", "not available/unknown", "not available", "none", "prefer not to display"}
WEEK = ["mo", "tu", "we", "th", "fr", "sa", "su"]


def raw(state: str, city: str) -> list[dict]:
    """The printed rows of one place, from the source tables."""
    out = []
    for path in SOURCES:
        for r in read_only(path).execute("select same, path, page, name, npi, city, zip, phone, specialty, fields from rows where problems='' and state=? and city=? collate nocase", (state, city)):
            f = json.loads(r["fields"])
            told = lambda k: " ".join(str(f.get(k) or "").split())  # noqa: E731
            clean = lambda t: "" if t.lower() in EMPTY else t  # noqa: E731
            out.append({**dict(r), "hospitals": clean(told("hospitals")), "hours": clean(told("hours")), "ages": clean(told("ages") or told("ages_treated"))})
    return out


def is_open(hours: str, day: int) -> bool:
    """Read from left to right: day names are collected until a pair of times comes."""
    days: list[int] = []
    tokens = re.findall(r"[A-Za-z]+(?=[\s,&:-]*(?:[A-Za-z]|-|\d))|-(?=\s*[A-Z][a-z]?\b(?!M))|\d{1,2}:\d{2}\s*[AP]M", hours)
    times: list[str] = []
    until = False
    for t in tokens:
        if t[0].isdigit():
            times.append(re.sub(r"^0|\s", "", t))
            if len(times) == 2:
                if day in days and times[0] != times[1]:
                    return True
                days, times = [], []
        elif t == "-":
            until = bool(days)
        elif t.upper() not in ("AM", "PM"):
            d = next((i for i, w in enumerate(WEEK) if w == {"m": "mo", "t": "tu", "w": "we", "f": "fr"}.get(t.lower(), t.lower()[:2])), None)
            if d is None:
                continue
            if until:
                k = days[-1]
                while k != d:
                    k = (k + 1) % 7
                    days.append(k)
            else:
                days.append(d)
            until = False
    return False


def make_sources_set(con: sqlite3.Connection, seed: int = 41) -> list[dict]:
    rng = random.Random(seed)
    old = RUNS / "index-340ad68f19.db"                       # the areas set aside for the tests were drawn on the data of that time
    held_back = test_areas(con, random.Random(7)) | (test_areas(read_only(old), random.Random(7)) if old.exists() else set())
    doubtful = {tuple(r) for r in con.execute("select state, city_key, specialty from doubtful")}
    unsafe = {r[0] for r in con.execute("select specialty from unsafe_specialties")}
    top, out, used = con.execute("select max(id) from records").fetchone()[0], [], set()
    office = {}

    def entry(same_rows: list[dict]) -> sqlite3.Row | None:
        return con.execute("select * from records where npi=? and city_key=? and substr(zip,1,5)=? limit 1", (same_rows[0]["npi"], plain(same_rows[0]["city"]), same_rows[0]["zip"][:5])).fetchone()

    def key(rows: list[dict]) -> dict:
        got: dict = {}
        for r in rows:
            p = got.setdefault(r["npi"], {"npi": r["npi"], "names": [], "phones": [], "offices": [], "pages": {}})
            e = entry([r])
            p["phones"] = sorted({*p["phones"], *phones_in(r["phone"])})
            p["offices"] = sorted({*p["offices"], *([e["office"]] if e else [])})
            p["pages"][r["path"]] = sorted({*p["pages"].get(r["path"], []), r["page"]})
        for npi, p in got.items():
            p["names"] = sorted(x[0] for x in con.execute("select distinct name from records where npi=?", (npi,)))
        return {"providers": got, "count": len(got)}

    def one(kind: str, n: int) -> dict | None:
        r = con.execute("select * from records where id=?", (rng.randrange(1, top + 1),)).fetchone()
        if not r or not r["npi"] or r["state"] not in STATES or not r["city_key"] or (r["state"], r["zip"][:3]) in held_back:
            return None
        s, place = r["specialties"].split("; ")[0], f"{r['city'].title()}, {r['state']}"
        if not s or s in unsafe or (r["state"], r["city_key"], s) in doubtful or len(s) > 45:
            return None
        if kind != "not printed" and not 3 <= con.execute(f"select count(distinct provider) from records where state=? and city_key=? and {EXISTS}", (r["state"], r["city_key"], s)).fetchone()[0] <= 60:
            return None
        here = office.setdefault((r["state"], r["city"]), None) or raw(r["state"], r["city"])
        office[r["state"], r["city"]] = here
        ids = {x[0] for x in con.execute(f"select npi from records where state=? and city_key=? and {EXISTS}", (r["state"], r["city_key"], s))}
        if "" in ids:
            return None
        squeeze = lambda t: re.sub(r"[^a-z]", "", re.split(r"\s/\s", t)[0].lower())  # noqa: E731
        rows = [x for x in here if x["npi"] in ids and squeeze(x["specialty"]) == s.replace(" ", "")]
        if any((z[0], z[1][:3]) in held_back for npi in ids for z in con.execute("select state, zip from records where npi=?", (npi,))):
            return None
        base = {"mode": "set", "ask": "provider", "before": [], "where": {"state": r["state"], "city": r["city_key"], "specialties": [s]}}
        if kind == "hospital":
            texts = [x["hospitals"] for x in rows if x["hospitals"]]
            single = [t for t in texts if 2 <= len(plain(t).split()) <= 7 and "," not in t and len(re.findall(r"(?i)hosp|medical c|med c", t)) == 1]
            if not single:
                return None
            h = rng.choice(single)
            fits = [x for x in rows if f" {plain(h)} " in f" {plain(x['hospitals'])} "]
            k = key(fits)
            if not 1 <= k["count"] <= 15 or k["count"] == len(ids):
                return None
            return {**base, "text": ASK["hospital"][n % 2].format(s=s, p=place, h=h), "key": k, "where": {**base["where"], "hospital": plain(h)}}
        if kind == "opening hours":
            day = 5 if n % 4 else 6
            fits = [x for x in rows if x["hours"] and is_open(x["hours"], day)]
            k, name = key(fits), ("Saturday", "Sunday")[day - 5]
            if n % 3 == 2:
                words = [w for w in sorted(WORDS) if s in WORDS[w] and not w.startswith("someone")]
                if not words or not fits:
                    return None
                word = rng.choice(words)
                more = [x for x in here if any(squeeze(x["specialty"]) == v.replace(" ", "") for v in WORDS[word]) and x["hours"] and is_open(x["hours"], day)]
                return {**base, "mode": "any", "text": ASK["word day"].format(d=name, p=place, a=f"{'an' if word[0] in 'aeiou' else 'a'} {word}"), "key": key(more), "where": {**base["where"], "specialties": WORDS[word], "day": day}}
            if not 1 <= k["count"] <= 15 or k["count"] == len(ids):
                return None
            return {**base, "text": ASK["day"].format(s=s, p=place, d=f"{name}s"), "key": k, "where": {**base["where"], "day": day}}
        if kind == "ages":
            age = rng.choice([1, 3, 5, 8, 11, 14, 16])
            ranges = [(x, tuple(map(int, m.groups()))) for x in rows if (m := re.fullmatch(r"(\d+) ?- ?(\d+)", x["ages"]))]
            fits, not_ = [x for x, (a, b) in ranges if a <= age <= b], [x for x, (a, b) in ranges if not a <= age <= b]
            k = key(fits)
            if not not_ or not 1 <= k["count"] <= 15 or {x["npi"] for x in fits} & {x["npi"] for x in not_}:
                return None
            return {**base, "text": ASK["age"].format(n=age, s=s, p=place), "key": k, "where": {**base["where"], "age": age}}
        name, what = person(r["name"]) and spoken(r["name"]), ("hours", "hospitals", "ages")[n % 3]
        mine = [x for x in here if x["npi"] == r["npi"]]
        if not name or not mine or any(x[what] for x in mine) or con.execute("select count(distinct provider) from records where name_key=?", (r["name_key"],)).fetchone()[0] != 1:
            return None
        if any(json.loads(f[0]).get(w) for src in SOURCES for f in read_only(src).execute("select fields from rows where npi=?", (r["npi"],)) for w in ((what, "ages_treated") if what == "ages" else (what,)) if str(json.loads(f[0]).get(w)).lower() not in EMPTY):
            return None                                       # another office prints it
        others = [x["hospitals"] for x in here if x["hospitals"] and 2 <= len(x["hospitals"].split()) <= 5 and "," not in x["hospitals"]]
        if what == "hospitals" and not others:
            return None
        text = {"hours": lambda: ASK["one day"].format(x=name, p=place, d=rng.choice(["Saturday", "Sunday"])), "hospitals": lambda: ASK["one hospital"].format(x=name, p=place, h=rng.choice(others)),
                "ages": lambda: ASK["one age"].format(x=name, p=place, n=rng.choice([4, 9, 15, 70]))}[what]()
        return {"mode": "open", "ask": "open", "before": [], "where": {}, "text": text, "key": {"providers": {}, "count": 0, "allowed": [r["npi"]], "say": [UNKNOWN], "never": [r"^\s*(yes|no)\b(?![^.]{0,40}(information|hours|ages?|hospitals?))"]},
                "good": {"status": "unclear", "text": "The directories don't say. Please call the office."}}

    for kind, size in COUNTS.items():
        rng.seed(f"{seed}-{kind}")
        n = tries = 0
        while n < size:
            tries += 1
            if tries > 60_000:
                raise RuntimeError(f"only {n} of {size} questions of the kind {kind}")
            q = one(kind, n)
            if q and q["text"] not in used:
                used.add(q["text"])
                n += 1
                out.append({"id": f"sources-{kind.replace(' ', '_')}-{n:03d}", "set": "practice", "type": kind, **q})
    return out
