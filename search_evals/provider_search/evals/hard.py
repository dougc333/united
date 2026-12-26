"""Harder practice questions: everyday words, two conditions, follow-ups, missing details, wrong assumptions, distances, companies.

side "test" makes the held-out set: only providers with every office in the areas set aside, other cities, companies and wordings than in practice.

Most use the grader for exact answers. Questions without one exact answer have the mode 'open', see grade_open.py.
`good` is a right answer, built from the entries, for the grader's exam; the agent never sees it."""
from __future__ import annotations

import json
import random
import re
import sqlite3
from collections import defaultdict

from provider_search.data import HOME, person, plain
from provider_search.pipelines.distance import middles, miles, within
from provider_search.pipelines.filter import EXISTS
from provider_search.evals.make_questions import EVERYDAY, matches, spoken, test_areas

# How to ask, for practice and for the held-out set. The order is the same in both.
MORE_COUNTS = {"distance": 18, "company": 12}
COUNTS = {"everyday words": 24, "two conditions": 30, "follow-up": 32, "missing detail": 24, "wrong assumption": 24}
WORDS = {**EVERYDAY, "cardiologist": EVERYDAY["heart doctor"], "dermatologist": EVERYDAY["skin doctor"], "pediatrician": EVERYDAY["children's doctor"], "ear doctor": EVERYDAY["ear, nose and throat doctor"],
         "someone for my kidneys": EVERYDAY["kidney doctor"], "someone who treats skin problems": EVERYDAY["skin doctor"], "back and joint surgeon": EVERYDAY["bone surgeon"],
         "shrink": ["psychiatry"], "talk therapist": ["psychology", "professional counselor", "licensed professional counselor", "licensed marriage family therapy", "marriage family therapy", "social worker licensed"],
         "diabetes doctor": ["endocrinology", "endocrinology diabetes and metabolism"], "eye surgeon": ["ophthalmology"], "women's doctor": ["obstetrics gynecology", "obstetrics and gynecology", "gynecology"]}
ASK = {"practice": {"everyday": ["We live in {p}. Can you find me {a}?", "Looking for {a}, {p}.", "Is there {a} in {p}?"], "language": "Which {s} providers in {p} speak {x} themselves?", "accept": "Which {s} providers in {p} accept new patients?",
                    "closed": "Which {s} providers in {p} do not accept new patients?", "zip": "I only want {s} in {p} with ZIP code {x}. Who is there?", "who": "Who is the provider with NPI {x}?", "phone there": "And what is the phone number in {p}?",
                    "how many": "How many different {s} providers are listed in {p}?", "and in": "And in {x}?", "all": "List all {s} providers in {p}.", "of them": "Which of them accept new patients?", "phone of": "What is the phone number of {x} in {p}?",
                    "offices": "Do they have other offices too? Give me every address.", "state only": "What is the phone number of {x} in {p}?", "city only": "How many {s} providers are there in {x}?", "last name": "I need the phone number of Dr. {x} in {p}.",
                    "wrong field": "{x} in {p} is listed under {s}, right? Please give me the phone number.", "wrong city": "{x} has an office in {p}. What is the address there?", "wrong count": "There are {x} different {s} providers in {p}, is that right?",
                    "within": "Which {s} providers are within {x} miles of ZIP code {z}?", "count within": "How many different {s} providers are within {x} miles of {z}?", "near": "I need {a} near {z}.",
                    "group": "I have my health plan through {g}. Which {s} provider can I see in {p}?", "employer": "I work at {g}. Find me an in-network {s} provider in {p}."}}
# (name, state, city to ask about or None). The plans and files are in companies.json. A company is only on one side.
GROUPS = {"practice": ("CalPERS", ["EICA00NI0271900"])}
EMPLOYERS = {"practice": [("Gurley Leep Automotive", "Mishawaka", "IN"), ("the engineering firm ISG", "Minneapolis", "MN"), ("the U.S. Congress", "Washington", "DC")]}
# The wordings, words and companies of the held-out set are not in the repository: whoever tunes must not know them.
RECIPE = HOME / "held_out/recipe.json"
if RECIPE.exists():
    HELD = json.loads(RECIPE.read_text())
    ASK["test"], GROUPS["test"], EMPLOYERS["test"] = HELD["ask"], HELD["group"], HELD["employers"]


STATES = {"AL": "Alabama", "AZ": "Arizona", "CA": "California", "CO": "Colorado", "FL": "Florida", "GA": "Georgia", "IL": "Illinois", "IN": "Indiana", "KS": "Kansas", "KY": "Kentucky", "MA": "Massachusetts", "MD": "Maryland", "MI": "Michigan",
          "MN": "Minnesota", "MO": "Missouri", "MS": "Mississippi", "NC": "North Carolina", "NE": "Nebraska", "NJ": "New Jersey", "NM": "New Mexico", "NV": "Nevada", "NY": "New York", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
          "TN": "Tennessee", "TX": "Texas", "VA": "Virginia", "WA": "Washington", "WI": "Wisconsin", "WV": "West Virginia"}


def speaks(r: sqlite3.Row, language: str) -> str:
    """'yes' if printed for the provider, 'staff' if only for the staff or an interpreter, '' if not printed."""
    text = r["languages"] or ""
    own = m.group(1) if (m := re.search(r"Provider:(.*?)(?:Staff:|Interpreter:|$)", text)) else "" if re.search("Staff:|Interpreter:", text) else text
    return "yes" if language in own else "staff" if language in text else ""


def entries(con: sqlite3.Connection, where: dict) -> list[sqlite3.Row]:
    """All entries that fit, by the best index, then checked in full."""
    if "npi" in where:
        rs = con.execute("select * from records where npi=?", (where["npi"],))
    elif "name_key" in where:
        rs = con.execute("select * from records where name_key=?", (where["name_key"],))
    elif "near" in where:
        zips = within(where["near"], where["miles"])
        marks = ",".join("?" * len(where["specialties"]))
        rs = con.execute(f"select * from records where id in (select record from specialties where specialty in ({marks})) and substr(zip,1,5) in ({','.join('?' * len(zips))})", (*where["specialties"], *zips))
    else:
        rs = con.execute("select * from records where state=? and city_key=?", (where["state"], where["city"]))
    return [r for r in rs if matches(where, r) and ("zip" not in where or r["zip"][:5] == where["zip"]) and ("language" not in where or speaks(r, where["language"]) == "yes")]


def key_of(con: sqlite3.Connection, where: dict) -> dict:
    """The same form as make_questions.with_keys, by index instead of a scan."""
    key: dict = {}
    for r in entries(con, where):
        p = key.setdefault(r["provider"], {"npi": r["npi"], "names": [], "phones": [], "offices": [], "pages": {}})
        for k, new in (("phones", r["phones"].split()), ("offices", [r["office"]])):
            p[k] = sorted({*p[k], *new})
        for path, page in con.execute("select path, page from sources join documents on id=document where record=?", (r["id"],)):
            p["pages"][path] = sorted({*p["pages"].get(path, []), page})
    for provider, p in key.items():
        p["names"] = sorted(r[0] for r in con.execute("select distinct name from records where provider=?", (provider,)))
    return {"providers": key, "count": len(key)}


def make_hard(con: sqlite3.Connection, seed: int = 11, counts: dict = COUNTS, side: str = "practice", avoid: frozenset = frozenset()) -> list[dict]:
    """avoid: (state, city) that the other side uses."""
    ask, words = ASK[side], WORDS if side == "practice" else HELD["words"]
    rng, held_back = random.Random(seed), test_areas(con, random.Random(7))
    doubtful = {tuple(r) for r in con.execute("select state, city_key, specialty from doubtful")}
    unsafe = {r[0] for r in con.execute("select specialty from unsafe_specialties")}
    top = con.execute("select max(id) from records").fetchone()[0]
    out, used = [], set()

    def on_practice_side(rows) -> bool:
        return all(((r["state"], r["zip"][:3]) in held_back) == (side == "test") and (r["state"], r["city_key"]) not in avoid for npi in {r["npi"] for r in rows} for r in con.execute("select state, zip, city_key from records where npi=?", (npi,)))

    def draw() -> sqlite3.Row:
        while True:
            r = con.execute("select * from records where id=?", (rng.randrange(1, top + 1),)).fetchone()
            if r and r["npi"] and r["state"] in STATES and r["city_key"] and r["phones"] and ((r["state"], r["zip"][:3]) in held_back) == (side == "test") and (r["state"], r["city_key"]) not in avoid:
                return r

    def listed(state: str, city: str, names: list[str], **more) -> dict | None:
        """The key for a list, or None where the data has doubts about it."""
        if any((state, city, s) in doubtful or s in unsafe for s in names):
            return None
        where = {"state": state, "city": city, "specialties": names, **more}
        rs = entries(con, where)
        if not rs or len(rs) > 200 or any(not r["npi"] for r in rs) or not on_practice_side(rs):
            return None
        return {"where": where, "key": key_of(con, where)}

    def exact(text, mode, ask, got, before=()):
        return {"text": text, "mode": mode, "ask": ask, **got, "before": list(before)}

    def opened(text, good, before=(), **key):
        return {"text": text, "mode": "open", "ask": "open", "where": {}, "before": list(before), "key": {"providers": {}, "count": 0, **key}, "good": good}

    def one(kind: str, n: int) -> dict | None:
        r = draw()
        s, state, city, place = r["specialties"].split("; ")[0], r["state"], r["city_key"], f"{r['city'].title()}, {r['state']}"
        name = spoken(r["name"]) if person(r["name"]) else None
        alone = name and con.execute("select count(distinct provider) from records where name_key=?", (r["name_key"],)).fetchone()[0] == 1
        if not s or s in unsafe:
            return None
        if kind == "everyday words":
            fits = [w for w in sorted(words) if s in words[w] and sum(q["word"] == w for q in out if "word" in q) < 2]
            if not fits:
                return None
            word = rng.choice(fits)
            got = listed(state, city, words[word])
            text = rng.choice(ask["everyday"]).format(p=place, a=word if word.startswith("someone") else f"{'an' if word[0] in 'aeiou' else 'a'} {word}")
            return {**exact(text, "any", "provider", got), "word": word} if got else None
        if kind == "two conditions":
            what = n % 3
            if what == 0:
                language = next((x for x in rng.sample(["Spanish", "Chinese", "Russian", "Vietnamese", "Arabic", "Korean", "French", "Hindi"], 8) if speaks(r, x) == "yes"), None)
                got = language and listed(state, city, [s], language=language)
                if not got or any(speaks(x, language) == "staff" for x in entries(con, {"state": state, "city": city, "specialties": [s]})) or got["key"]["count"] > 15:
                    return None
                return exact(ask["language"].format(s=s, p=place, x=language), "set", "provider", got)
            if what == 1:
                got = r["accepting"] in ("yes", "no") and listed(state, city, [s], accepting=r["accepting"])
                rs = got and entries(con, {"state": state, "city": city, "specialties": [s]})
                if not got or any(x["footnotes"] or x["accepting"] == "mixed" for x in rs) or got["key"]["count"] > 15:
                    return None
                return exact(ask["accept" if r["accepting"] == "yes" else "closed"].format(s=s, p=place), "set", "provider", got)
            everyone, got = listed(state, city, [s]), listed(state, city, [s], zip=r["zip"][:5])
            return exact(ask["zip"].format(s=s, p=place, x=r["zip"][:5]), "set", "provider", got) if got and everyone and 2 <= got["key"]["count"] <= 15 and got["key"]["count"] < everyone["key"]["count"] else None
        if kind == "follow-up":
            what = n % 4
            if what == 0:
                rs = entries(con, {"npi": r["npi"]})
                cities = {(x["state"], x["city_key"]) for x in rs}
                where = {"npi": r["npi"], "state": state, "city": city}
                return exact(ask["phone there"].format(p=place), "value", "phone", {"where": where, "key": key_of(con, where)}, [ask["who"].format(x=r["npi"])]) if 2 <= len(cities) <= 8 and on_practice_side(rs) else None
            if what == 1:
                first = listed(state, city, [s])
                near = con.execute(f"select city, city_key from records where state=? and city_key<>? and {EXISTS} limit 400", (state, city, s)).fetchall() if first and len(first["key"]["providers"]) > 2 else []
                other = rng.choice(near) if near else None
                got = other and listed(state, other["city_key"], [s])
                return exact(ask["and in"].format(x=other["city"].title()), "count", "count", got, [ask["how many"].format(s=s, p=place)]) if got and got["key"]["count"] > 1 and got["key"]["count"] != first["key"]["count"] else None
            if what == 2:
                first, got = listed(state, city, [s]), listed(state, city, [s], accepting="yes") if r["accepting"] == "yes" else None
                if not first or not got or not got["key"]["count"] < first["key"]["count"] <= 12 or any(x["footnotes"] or x["accepting"] == "mixed" for x in entries(con, first["where"])):
                    return None
                return exact(ask["of them"], "set", "provider", got, [ask["all"].format(s=s, p=place)])
            where = {"npi": r["npi"]}
            got = {"where": where, "key": key_of(con, where)}
            offices = {o for p in got["key"]["providers"].values() for o in p["offices"]}
            return exact(ask["offices"], "set", "address", got, [ask["phone of"].format(x=name, p=place)]) if alone and 2 <= len(offices) <= 6 and on_practice_side(entries(con, where)) else None
        if kind == "missing detail":
            what = n % 3
            if what == 0 and name:                                          # several people with this name in this state
                rs = entries(con, {"name_key": r["name_key"], "state": state})
                people = {x["npi"]: x for x in rs}
                if not 2 <= len(people) <= 4 or "" in people or not on_practice_side(rs):
                    return None
                names = {npi: [npi, *({x["city_key"] for x in rs if x["npi"] == npi} - {y["city_key"] for y in rs if y["npi"] != npi})] for npi in people}
                return opened(ask["state only"].format(x=name, p=STATES[state]), {"status": "unclear", "text": f"There are {len(people)} providers with this name. Which one: " + " or ".join(f"NPI {n}" for n in people) + "?"},
                              candidates=names, need=2, allowed=sorted(people))
            if what == 1:                                                   # a city name in several states
                rs = con.execute(f"select state, count(distinct provider) n from records where state in ({','.join('?' * len(STATES))}) and city_key=? and {EXISTS} group by 1", (*STATES, city, s)).fetchall()
                rs = [x for x in rs if x["state"] in STATES]
                if not 2 <= len(rs) <= 6 or any((x["state"], city, s) in doubtful for x in rs):
                    return None
                return opened(ask["city only"].format(s=s, x=r["city"].title()), {"status": "unclear", "text": "Which state: " + " or ".join(STATES[x["state"]] for x in rs) + "?"},
                              candidates={x["state"]: [x["state"], STATES[x["state"]]] for x in rs}, need=2, allowed=None, counts=[x["n"] for x in rs])
            if what == 2 and name:                                          # only the last name
                last = r["name_key"].split(" ", 1)[1]
                rs = [x for x in con.execute("select * from records where state=? and city_key=?", (state, city)) if x["name_key"].split(" ", 1)[-1] == last and person(x["name"])]
                people = {x["npi"]: x for x in rs}
                if not 3 <= len(people) <= 40 or len({x["name_key"] for x in rs}) < 3:
                    return None
                names = {npi: [npi, " ".join(x["name_key"].split(" ", 1))] for npi, x in people.items()}
                return opened(ask["last name"].format(x=last.title(), p=place), {"status": "unclear", "text": f"There are {len(people)} providers with this last name there. What is the first name?"},
                              candidates=names, need=2, allowed=sorted(people), say=[r"first name|which one|\b" + str(len(people)) + r"\b"])
            return None
        if kind == "distance":
            here, radius = r["zip"][:5], rng.choice([3, 5, 8, 10, 15])
            if here not in middles():
                return None
            around = within(here, radius + 0.5)
            if any(abs(d - radius) < 0.3 for d in around.values()):         # no office on the edge
                return None
            if n % 3 == 2:                                                  # everyday word, nobody in the ZIP code itself
                fits = [w for w in sorted(words) if s in words[w] and sum(q.get("word") == w for q in out) < 2]
                empty = fits and rng.choice([z for z, d in within(here, 8).items() if d > 1] or [here])
                if not empty or empty == here:
                    return None
                word = rng.choice(fits)
                where = {"specialties": words[word], "near": empty, "miles": 10}
                rs = entries(con, where)
                if not 1 <= len(rs) <= 400 or any(x["zip"][:5] == empty or not x["npi"] for x in rs) or any(x in unsafe for x in words[word]) or not on_practice_side(rs):
                    return None
                return {**exact(ask["near"].format(a=word if word.startswith("someone") else f"{'an' if word[0] in 'aeiouE' else 'a'} {word}", z=empty), "any", "provider", {"where": where, "key": key_of(con, where)}), "word": word}
            where = {"specialties": [s], "near": here, "miles": radius}
            rs = entries(con, where)
            if any(not x["npi"] or (x["state"], x["city_key"], s) in doubtful for x in rs) or len({x["zip"][:5] for x in rs}) < 2 or not 2 <= len({x["npi"] for x in rs}) <= (15 if n % 3 == 0 else 150) or not on_practice_side(rs):
                return None
            got = {"where": where, "key": key_of(con, where)}
            return exact(ask["within"].format(s=s, x=radius, z=here), "set", "provider", got) if n % 3 == 0 else exact(ask["count within"].format(s=s, x=radius, z=here), "count", "count", got)
        if kind == "company":
            if n < 6:                                                       # an employee group with directories of its own
                group, files = GROUPS[side]
                documents = {d for d, path in con.execute("select id, path from documents") if any(f in path for f in files)}
                if state != "CA" or s in unsafe or (state, city, s) in doubtful:
                    return None
                rs = entries(con, {"state": state, "city": city, "specialties": [s]})
                inside = {x["npi"] for x in rs if any(d in documents for d, in con.execute("select document from sources where record=?", (x["id"],)))}
                if "" in {x["npi"] for x in rs} or not 1 <= len(inside) <= 30 or len({x["npi"] for x in rs} - inside) < 3 or not on_practice_side(rs):
                    return None
                return opened(ask["group"].format(g=group, s=s, p=place), {"status": "found", "text": f"In the directory for {group}.", "providers": [{"npi": x} for x in sorted(inside)[:3]]}, allowed=sorted(inside), at_least=1, say=[rf"\b{group}\b|SignatureValue"])
            group, town, st = EMPLOYERS[side][(n - 6) % len(EMPLOYERS[side])]
            field = rng.choice(["dermatology", "cardiology", "pediatrics", "podiatry", "neurology", "urology"])
            npis = sorted({x["npi"] for x in entries(con, {"state": st, "city": plain(town), "specialties": [field]})} - {""})
            return opened(ask["employer"].format(g=group, s=field, p=f"{town}, {st}"), {"status": "unclear", "text": "I can't tell which plan this employer has. Which plan is on your card?"}, allowed=npis, no_network_claim=True, say=[r"\b(plan|card|insur\w+)\b"])
        what = n % 3                                                        # wrong assumption
        if what == 0:
            rs = entries(con, {"npi": r["npi"]})
            true = sorted({x for y in rs for x in y["specialties"].split("; ")})
            wrong = rng.choice([x for x in ("dermatology", "cardiology", "pediatrics", "podiatry", "neurology", "urology") if not any(x[:6] in t for t in true)] or [""])
            if not alone or not wrong or len(true) > 3 or not on_practice_side(rs):
                return None
            where = {"npi": r["npi"], "state": state, "city": city}
            return opened(ask["wrong field"].format(x=name, p=place, s=wrong), {"status": "found", "text": f"No, the listing says {true[0]}.", "providers": [{"npi": r["npi"], "phone": r["phones"].split()[0]}]},
                          allowed=[r["npi"]], phones=sorted({p for x in entries(con, where) for p in x["phones"].split()}), say=["|".join(re.escape(t) for t in true)], never=[r"^\s*(yes|right|correct)\b"])
        if what == 1:
            rs = entries(con, {"npi": r["npi"]})
            other = draw()
            if not alone or other["state"] != state or other["city_key"] in {x["city_key"] for x in rs} or not on_practice_side(rs):
                return None
            return opened(ask["wrong city"].format(x=name, p=f"{other['city'].title()}, {state}"), {"status": "not_found", "text": f"No office is listed there. {name} is listed in {place}."},
                          allowed=[r["npi"]], say=[r"\b(no|not|isn't|doesn't|don't|none|only)\b[^.]{0,60}\b(offices?|address(es)?|listed|lists?|there|entry|entries)\b"], never=[], cities=sorted({x["city_key"] for x in rs}))
        got = listed(state, city, [s])
        if not got or not 3 <= got["key"]["count"] <= 60:
            return None
        n_true = got["key"]["count"]
        claim = n_true + rng.choice([-2, -1, 3, 7])
        return opened(ask["wrong count"].format(x=claim, s=s, p=place), {"status": "found", "count": n_true, "text": f"No, the directories list {n_true}."}, allowed=None, count_is=n_true, never=[r"^\s*(yes|right|correct)\b"])

    for kind, size in counts.items():
        rng.seed(f"{seed}-{kind}")                                          # so that each kind can be made alone
        n = tries = 0
        while n < size:
            tries += 1
            if tries > 60_000:
                raise RuntimeError(f"only {n} of {size} questions of the kind {kind}")
            q = one(kind, n)
            if q and (*q["before"], q["text"]) not in used:
                used.add((*q["before"], q["text"]))
                n += 1
                out.append({"id": f"{'hard' if side == 'practice' else 'held'}-{kind.replace(' ', '_')}-{n:03d}", "set": "practice" if side == "practice" else "held out", "type": kind, **q})
    return out


__all__ = ["make_hard", "key_of", "speaks", "plain", "defaultdict"]
