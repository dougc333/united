"""Thousands of practice questions made by code, to see whether a change of the search is general or only fits a few hundred questions.

Half of the states are for tuning, the other half only for checking. Everyday words and typing errors come from public_words.json (Wikipedia), not from the author of the search.
The sentences are still put together from parts written by the author, so they are easier and more regular than real people's questions."""
from __future__ import annotations

import json
import random
import re
import sqlite3
from functools import lru_cache

from provider_search.data import HOME, RUNS, npi_ok, person, plain, read_only
from provider_search.evals.guardrails import fingerprint, pieces
from provider_search.evals.hard import EXISTS, STATES as NAMES, WORDS, spoken, test_areas

KINDS = ("NPI", "phone", "name", "name misspelled", "last name and field", "facility", "field as printed", "field misspelled", "everyday word", "city misspelled", "ZIP code", "short list", "unknown NPI")
STATES = {**NAMES, "ID": "Idaho", "SD": "South Dakota", "IA": "Iowa", "WY": "Wyoming", "PA": "Pennsylvania", "UT": "Utah"}
# Ordered by size and dealt out as tune, check, check, tune: both halves get large and small states.
ORDER = "CA TX NY WA NC VA OH TN FL MO AZ IN KS KY CO WI MS NE NM MN ID NJ OR SD WV IA WY PA".split()
SIDE = {s: ("tune", "check", "check", "tune")[i % 4] for i, s in enumerate(ORDER)}

START = ["", "", "", "hi, ", "Hello. ", "Hey there, ", "Good morning, ", "ok so ", "Quick question: ", "Thanks for helping. "]
END = ["", "", "", "?", "?", ".", " please", " please.", " thanks", ", thank you!", " asap", ". It's for my wife.", ". It is for my dad.", " if possible"]
FIND = ["looking for {a}", "I need {a}", "need to see {a}", "can you find {a}", "who is {a}", "find me {a}", "is there {a}", "we want {a}", "any good options for {a}", "I was told to see {a}", "where can I find {a}", "do you have {a}", "{a}", "trying to locate {a}",
        "my husband needs {a}", "I'd like to make an appointment with {a}", "help me find {a}", "search {a}", "recommend {a}", "I'm after {a}"]
NAME = ["phone number for {x}", "how do I reach {x}", "{x}", "contact info {x}", "is {x} still practicing", "I want to book with {x}", "{x} phone", "where is {x}'s office", "need the address of {x}", "do you list {x}", "my doctor is {x}", "Dr {x}", "can I get the number of {x}",
        "I'm a patient of {x}, what's the office number", "look up {x}", "who is {x}"]
IN = ["in {p}", "in {p}", "near {p}", "around {p}", "{p}", "located in {p}", "at {p}", "close to {p}", "in the {p} area"]
NUMBER = ["NPI {n}", "npi number {n}", "{n}", "who has NPI {n}", "whose npi is {n}", "look up {n}", "provider with the national provider identifier {n}", "my referral says {n}, who is that", "I have this number: {n}", "is {n} in the directory"]
PHONE = ["who can be reached at {n}", "missed call from {n}, who is it", "{n}", "whose number is {n}", "is {n} a doctor's office", "reverse lookup {n}", "I wrote down {n} but forgot the name", "which office answers {n}"]
LIST = ["all {s} {p}", "give me every {s} listed {p}", "{s} {p}, the full list", "what are the {s} options {p}", "show {s} {p}", "I want to compare {s} providers {p}"]


@lru_cache(maxsize=1)
def public() -> dict:
    return json.loads((HOME / "public_words.json").read_text())


def misspell(word: str, rng: random.Random) -> str | None:
    """One or two errors of the kinds people make, drawn as often as they come in Wikipedia's list."""
    p = public()
    times = rng.choices([1, 2], [p["errors_in_a_word"].get("1", 0), p["errors_in_a_word"].get("2", 0)])[0]
    out = word.lower()
    for _ in range(times):
        fits = [(a, b, n) for a, b, n in p["errors"] if a and a in out]
        if not fits:
            return None
        a, b, _n = rng.choices(fits, [n for *_, n in fits])[0]
        i = rng.choice([m.start() for m in re.finditer(f"(?={re.escape(a)})", out)])
        out = out[:i] + b + out[i + len(a):]
    return out if out != word.lower() and len(out) > 3 and out.isalpha() else None


@lru_cache(maxsize=1)
def people_words() -> list[tuple[str, tuple[str, ...]]]:
    """(what people call it, the specialties that are right). Names for the same field that the directories print differently count alike."""
    alike = [set(v) for v in WORDS.values()]
    out = []
    for w in public()["words"].values():
        right = set(w["specialties"])
        for group in alike:
            if right & group:
                right |= group
        out += [(t, tuple(sorted(right))) for t in w["titles"]]
    return out


def place(r: sqlite3.Row, rng: random.Random, city: str | None = None) -> str:
    city, state = city or r["city"].title(), r["state"]
    return rng.choice([f"{city}, {state}", f"{city}, {state}", f"{city} {state}", f"{city}, {STATES[state]}", f"{city} {STATES[state]}", f"{city} {state.lower()}"])


def rough(text: str, rng: random.Random) -> str:
    """As typed on a phone: often no capitals and no punctuation. A state in small letters stays a state for a person."""
    if rng.random() < 0.35:
        text = text.lower()
    if rng.random() < 0.3:
        text = re.sub(r"[.,?!:](?= |$)", "", text)
    return " ".join(text.split())


def make_large(con: sqlite3.Connection, kind: str, side: str, size: int, seed: int = 101) -> list[dict]:
    rng = random.Random(f"{seed}-{kind}-{side}")
    old = RUNS / "index-340ad68f19.db"
    closed = test_areas(con, random.Random(7)) | (test_areas(read_only(old), random.Random(7)) if old.exists() else set())
    prints = HOME / "held_out/fingerprints.json"
    held = frozenset(json.loads(prints.read_text())) if prints.exists() else frozenset()
    unsafe = {r[0] for r in con.execute("select specialty from unsafe_specialties")}
    doubtful = {tuple(r) for r in con.execute("select state, city_key, specialty from doubtful")}
    ids = {s: con.execute("select min(id), max(id) from records where state=?", (s,)).fetchone() for s in ()}  # noqa: F841
    states = [s for s in ORDER if SIDE[s] == side]
    places = {s: [r[0] for r in con.execute("select city_key from records where state=? and city_key<>'' and zip<>''", (s,))] for s in states}
    weight = [len(places[s]) ** 0.5 for s in states]                    # large states more, but no state decides alone
    out, used, tries = [], set(), 0

    def free(provider: str) -> bool:
        return not any((r["state"], r["zip"][:3]) in closed for r in con.execute("select state, zip from records where provider=?", (provider,)))

    def who(where: str, *values) -> set[str]:
        return {r[0] for r in con.execute(f"select distinct provider from records where {where}", values)}

    while len(out) < size:
        tries += 1
        if tries > size * 400:
            raise RuntimeError(f"only {len(out)} of {size}: {kind}, {side}")
        state = rng.choices(states, weight)[0]
        city = rng.choice(places[state])
        rs = con.execute("select * from records where state=? and city_key=? limit 1 offset ?", (state, city, rng.randrange(400))).fetchone() or con.execute("select * from records where state=? and city_key=? limit 1", (state, city)).fetchone()
        r = rs
        if (state, r["zip"][:3]) in closed or not r["specialties"] or not free(r["provider"]):
            continue
        s = rng.choice(r["specialties"].split("; "))
        if s in unsafe or not s or len(s) > 45 or (state, city, s) in doubtful:
            continue
        here = f"state=? and city_key=? and {EXISTS}"
        short = ""                                       # the same question as an agent types it into the search
        p, mode, right, name = place(r, rng), "any", None, person(r["name"]) and spoken(r["name"])
        find = lambda what: f"{rng.choice(FIND).format(a=what)} {rng.choice(IN).format(p=p)}"  # noqa: E731
        article = lambda w: rng.choice([w, f"a {w}" if w[0].lower() not in "aeiou" else f"an {w}"])  # noqa: E731
        if kind in ("NPI", "unknown NPI"):
            n = r["npi"]
            if kind == "unknown NPI":
                n = str(rng.randrange(10**9, 2 * 10**9))
                if not npi_ok(n) or who("npi=?", n):
                    continue
                mode, right = "none", set()
            elif not n:
                continue
            short = n
            text, right, mode = rng.choice(NUMBER).format(n=n), right if right is not None else {r["provider"]}, "none" if kind == "unknown NPI" else "value"
        elif kind == "phone":
            if not r["phones"]:
                continue
            n = r["phones"].split()[0]
            short = n
            text = rng.choice(PHONE).format(n=rng.choice([n, f"({n[:3]}) {n[3:6]}-{n[6:]}", f"{n[:3]}-{n[3:6]}-{n[6:]}", f"{n[:3]}.{n[3:6]}.{n[6:]}", f"{n[:3]} {n[3:6]} {n[6:]}"]))
            right = {x[0] for x in con.execute("select distinct provider from records where id in (select record from phones where phone=?)", (n,))}
        elif kind in ("name", "name misspelled"):
            if not name:
                continue
            right, first, last = who("name_key=? and state=? and city_key=?", r["name_key"], state, city), *name.split(" ", 1)
            if kind == "name misspelled":
                if rng.random() < 0.75:
                    wrong = misspell(last, rng)
                    if not wrong or plain(f"{first} {wrong}") == r["name_key"] or who("name_key=? and state=?", plain(f"{first} {wrong}"), state):
                        continue
                    last = wrong.title()
                else:
                    wrong = misspell(first, rng)
                    if not wrong or who("name_key=? and state=?", plain(f"{wrong} {last}"), state):
                        continue
                    first = wrong.title()
            short = f"{first} {last} {city.title()} {state}"
            text = f"{rng.choice(NAME).format(x=rng.choice([f'{first} {last}', f'{first} {last}', f'{last}, {first}']))} {rng.choice(IN).format(p=p)}"
        elif kind == "last name and field":
            if not name:
                continue
            last = r["name_key"].split(" ", 1)[1]
            right = {x["provider"] for x in con.execute(f"select provider, name_key from records where {here}", (state, city, s)) if x["name_key"].split(" ", 1)[-1] == last}
            short = f"{last.title()} {s} {city.title()} {state}"
            text = f"{rng.choice(['Dr. {l}, {s},', 'doctor {l} ({s})', '{s} named {l}', '{l} who does {s}', 'I only remember the last name {l}, {s},']).format(l=last.title(), s=s)} {rng.choice(IN).format(p=p)}"
        elif kind == "facility":
            if name or person(r["name"]) or not 2 <= len(plain(r["name"]).split()) <= 8 or "," in r["name"]:
                continue
            right = who("name_key=? and state=? and city_key=?", r["name_key"], state, city)
            short = f"{r['name']} {city.title()} {state}"
            text = f"{rng.choice(NAME[:3] + NAME[3:4] + NAME[6:10] + NAME[14:15]).format(x=r['name'])} {rng.choice(IN).format(p=p)}"
        elif kind in ("field as printed", "field misspelled", "city misspelled"):
            said, town = s, city
            if kind == "field misspelled":
                ws = s.split()
                i = max(range(len(ws)), key=lambda j: len(ws[j]))
                wrong = misspell(ws[i], rng) if len(ws[i]) > 5 else None
                if not wrong:
                    continue
                said = " ".join([*ws[:i], wrong, *ws[i + 1:]])
            if kind == "city misspelled":
                wrong = misspell(city, rng) if city.isalpha() and len(city) > 4 else None
                if not wrong or con.execute("select 1 from records where city_key=? limit 1", (wrong,)).fetchone():
                    continue
                p, town = place(r, rng, wrong.title()), wrong
            short = f"{said} {town.title()} {state}"
            right, text = who(here, state, city, s), find(article(said))
        elif kind == "everyday word":
            fits = [(w, ss) for w, ss in people_words() if s in ss]
            if not fits:
                continue
            w, ss = rng.choice(fits)
            short = f"{w} {city.title()} {state}"
            right, text = set().union(*(who(here, state, city, x) for x in ss)), find(article(w))
        elif kind == "ZIP code":
            z = r["zip"][:5]
            short = f"{s} {z}"
            right, text = who(f"substr(zip,1,5)=? and {EXISTS}", z, s), f"{rng.choice(FIND).format(a=article(s))} {rng.choice(['in {z}', 'near {z}', '{z}', 'zip code {z}', 'my zip is {z}']).format(z=z)}"
        else:                                                         # short list
            right = who(here, state, city, s)
            if not 2 <= len(right) <= 8:
                continue
            short = f"{s} {city.title()} {state}"
            mode, text = "set", rng.choice(LIST).format(s=s, p=rng.choice(IN).format(p=p))
        text = rough(rng.choice(START) + text + rng.choice(END), rng)
        q = {"id": f"large-{side}-{kind.replace(' ', '_')}-{len(out) + 1:04d}", "set": side, "state": state, "type": kind, "text": text, "keywords": short, "mode": mode, "right": sorted(right)}
        if text in used or len(right) > 3000 or (kind != "unknown NPI" and not right):
            continue
        if held and any(fingerprint(x) in held for x in pieces({"text": text, "key": {"providers": {}}}) | {x for x in right if x.isdigit()}):
            continue
        used.add(text)
        out.append(q)
    return out
