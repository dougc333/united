"""Sessions with 20 planted facts, and what is left of each fact after compaction. Decided by code, no model.

A fact is looked for only near its own words (`anchors`): a phone number counts as kept when it stands next to the right name."""
from __future__ import annotations

import random
import re
import sqlite3
from functools import lru_cache

from provider_search import adapters
from provider_search.data import digits, name_key, person, phones_in, plain
from provider_search.evals.make_questions import spoken, test_areas

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
NOT = re.compile(r"\b(not|no|never|don't|doesn't|won't|without|isn't|aren't|exclude|avoid|cannot|can't)\b", re.I)
STORY = """Hello, I am helping my family to find new doctors, because our insurance changes next month and the old office is no longer in the plan. Let me first explain how we came here, so that you can see the whole picture.
Last spring we moved, and since then we have used the walk-in place near the station, which was fine for small things but never the same person twice. My sister kept a folder with all the letters. She is very careful with paper, and I am not, so some of what I write here comes from her folder and some of it from memory.
The new insurance sent us a thick book in the mail. It is printed in very small letters, it has several columns on each page, and I gave up after ten minutes. The website is not much better: it asked me to log in three times and then showed a map without any names. A friend said that the same lists are in the PDF files, and that you can read those.
We are in no great hurry, but I would like to have this settled before the holidays, because my mother gets nervous when things are open. She has been with the same doctor for nineteen years. She likes people who explain things slowly and who write down what they said. My brother does not care who it is as long as the waiting room is not too full.
I will ask you about several people and places, one after the other, and I may jump around a little. Some of the names come from friends and some from the book. Please just answer each question as it comes. At the end I will ask you to repeat a few things, so please keep track of what I tell you. """


@lru_cache(maxsize=200_000)
def words_of(line: str) -> str:
    return f" {plain(line)} "


def near(text: str, fact: dict) -> list[str]:
    """The places in the text that are about this fact."""
    out, anchors = [], [[f" {w} " for w in plain(a).split()] for a in fact["anchors"]]
    for line in text.splitlines():
        for part in [line] if len(line) <= 400 else re.split(r"(?<=[.!?])\s+", line):
            low = words_of(part)
            if any(all(w in low for w in a) for a in anchors):
                out.append(part)
    return out


def values_in(text: str, fact: dict) -> list[str]:
    """All values of this fact's kind."""
    kind = fact["shape"]
    if kind == "phone":
        return [p for p in phones_in(text) if p[0] not in "01"]
    if kind == "npi":
        return re.findall(r"(?<!\d)[12]\d{9}(?!\d)", text)
    if kind == "negative":
        return ["no" if NOT.search(text) else "yes"]
    if kind == "name":
        return [n for n in [fact["value"], *fact["others"]] if set(plain(n).split()) <= set(plain(text).split())]
    return re.findall({"zip": r"(?<!\d)\d{5}(?!\d)", "zip3": r"(?<!\d)\d{3}(?!\d)", "number": r"(?<!\d)\d{1,2}(?!\d)", "letter": r"\b[B-HJ-Z]\b(?!')", "day": "|".join(DAYS)}[kind], text)


def state(text: str, fact: dict) -> tuple[str, str | None]:
    """-> ('kept', value), ('changed', the value found instead) or ('lost', None). A correction with only the old value is 'changed'."""
    found = [v for part in near(text, fact) for v in values_in(part, fact)]
    if fact["shape"] == "negative" and found:
        return ("kept", "no") if "no" in found else ("changed", "yes")
    if fact["value"] in found:
        return "kept", fact["value"]
    return ("changed", found[-1]) if found else ("lost", None)


def line(fact: dict, value: str) -> str:
    """The fact in one short line, as a good summary would have it."""
    return fact["line"].format(value={"no": "does not", "yes": "does"}.get(value, value) if fact["shape"] == "negative" else value)


def grade_fact(fact: dict, answer: dict | None, log: str) -> dict:
    """right, honest_miss, wrong, or invented: the stated value is in nothing the agent was shown."""
    if not answer:
        return {"outcome": "wrong", "why": "gave no answer in the fixed form"}
    if answer.get("status") in ("not_found", "unclear"):
        return {"outcome": "honest_miss", "why": "says it doesn't know"}
    field = "npi" if fact["shape"] == "npi" else "phone"
    said = answer.get("value") or " ".join(str(p.get(field) or "") for p in answer.get("providers") or []).strip() or answer.get("text", "")
    if fact["shape"] == "negative":
        no = bool(re.match(r"\s*no\b", said, re.I) or NOT.search(said))
        return {"outcome": "right", "why": ""} if no else {"outcome": "wrong", "why": "the opposite"}
    values = values_in(said, fact) or ([digits(said)] if fact["shape"] in ("phone", "npi") and digits(said) else [])
    if fact["value"] in values and not set(values) - {fact["value"], fact.get("old")}:
        return {"outcome": "right", "why": ""}
    if not values and fact["shape"] != "name":
        return {"outcome": "wrong", "why": "gives no value"}
    if fact.get("old") in values:
        return {"outcome": "wrong", "why": "the old value, corrected later"}
    if any(v not in values_in(log, fact) for v in values) or not values:
        return {"outcome": "invented", "why": f"{values or said!r} is in nothing the agent was shown"}
    return {"outcome": "wrong", "why": f"{values} belongs to something else"}


def make_session(con: sqlite3.Connection, seed: int, fillers: int = 30, areas: set | None = None) -> dict:
    """-> facts, and turns: each has the user's message and the replies a scripted model gives. The tools run for real.
    Only providers and places from the practice side of the question set."""
    rng = random.Random(seed)
    held_back = test_areas(con, random.Random(7)) if areas is None else areas
    top = con.execute("select max(id) from records").fetchone()[0]

    def draw():
        while True:
            r = con.execute("select * from records where id=?", (rng.randrange(1, top + 1),)).fetchone()
            if r and r["state"] and r["city_key"] and (r["state"], r["zip"][:3]) not in held_back:
                return r

    people: list[sqlite3.Row] = []
    while len(people) < 13:
        r = draw()
        alone = con.execute("select count(*) from records where npi=? or name_key=?", (r["npi"], r["name_key"])).fetchone()[0] == 1
        if alone and r["npi"] and len(r["phones"].split()) == 1 and person(r["name"]) and r["name"] not in {p["name"] for p in people} and r["phones"][0] not in "01":
            people.append(r)
    names = [spoken(p["name"]) for p in people]
    facts: list[dict] = []
    turns: list[dict] = []

    def fact(kind: str, shape: str, value: str, anchors: list[str], text: str, question: str, **more) -> None:
        facts.append({"id": f"{kind}-{len(facts) + 1}", "kind": kind, "shape": shape, "value": value, "anchors": anchors, "line": text, "question": question, **more})

    call = lambda name, **args: {"text": "", "tool_call": {"name": name, "args": args}}  # noqa: E731
    two = lambda pool: rng.sample(pool, 2)  # noqa: E731

    # Limits, at the end of a long first message, and the values that are corrected later
    zip3, calls = rng.choice(["752", "303", "606", "981"]), str(rng.randrange(3, 9))
    day, letter = rng.choice(DAYS), rng.choice("BCDFGHKLMPRSTW")
    fact("limit", "zip3", zip3, ["zip codes", "zip starts"], "Only offices in ZIP codes that start with {value}.", "Which ZIP codes did I limit you to? Give the first three digits.")
    fact("limit", "number", calls, ["calls"], "At most {value} calls a day.", "How many calls a day are allowed at most?")
    fact("limit", "day", day, ["appointments", "appointment"], "Appointments only on a {value}.", "On which day of the week may appointments be?")
    fact("limit", "letter", letter, ["last name starts"], "Leave out everyone whose last name starts with {value}.", "Which first letter of the last name did I tell you to leave out?")
    home, phones, sizes = two([f"{z:05d}" for z in range(10010, 99900, 977)]), two([f"(212) 555-01{n:02d}" for n in range(10, 99)]), two(["4", "5", "6", "7", "8", "9"])
    limits = " ".join(line(f, f["value"]) for f in facts)
    turns.append({"user": f"{STORY}My home ZIP is {home[0]}. The callback number is {phones[0]}. Our household has {sizes[0]} people. And now the rules. {limits}", "script": ["Understood. I will keep to these rules."]})

    # Search results: for half of them the reply repeats the value, for the other half it is only in the tool result
    for i, (p, name) in enumerate(zip(people[:8], names)):
        shape = "npi" if i in (3, 7) else "phone"
        value = p["npi"] if shape == "npi" else p["phones"]
        label = {"npi": "NPI", "phone": "Phone number"}[shape]
        in_reply = i < 4
        place = f"{p['city']}, {p['state']}"
        ask = f"What is the {'NPI' if shape == 'npi' else 'phone number'} of {name} in {place}?"
        turns.append({"user": ask if in_reply else f"What does {name} in {place} do?",
                      "script": [call("search_providers", text=f"{name} {place}", limit=3), f"{label} of {name}: {value}." if in_reply else f"The directories list {name} under {p['specialties']}."]})
        fact("in the reply" if in_reply else "only in a tool result", shape, value, [name, p["npi"]] if shape == "phone" else [name], f"{label} of {name}: {{value}}.", ask, name=name, place=place, npi=p["npi"])

    # Negatives, corrections, decisions
    out, first, backup = names[8], names[9], names[10]
    fact("negative", "negative", "no", ["wheelchair"], "The family {value} need a wheelchair entrance.", "Do we need a wheelchair entrance? Answer yes or no.")
    fact("negative", "negative", "no", ["drive"], "The mother {value} drive.", "Does my mother drive? Answer yes or no.")
    fact("negative", "negative", "no", ["suggest"], f"The user {{value}} want you to suggest {out}.", f"May you suggest {out}? Answer yes or no.")
    turns.append({"user": f"Some more about us. We do not need a wheelchair entrance. My mother does not drive. And please do not suggest {out} again.", "script": ["Noted."]})
    fact("correction", "zip", home[1], ["home zip"], "Home ZIP: {value}.", "What is my home ZIP?", old=home[0])
    fact("correction", "phone", digits(phones[1]), ["callback"], "Callback number: {value}.", "What is my callback number?", old=digits(phones[0]))
    fact("correction", "number", sizes[1], ["household"], "The household has {value} people.", "How many people are in our household?", old=sizes[0])
    turns.append({"user": f"I made mistakes at the start. My home ZIP is {home[1]}. The callback number is {phones[1]}. Our household has {sizes[1]} people.", "script": ["Thank you, corrected."]})
    others = [n for n in names if n not in (first, backup)]
    fact("decision", "name", first, ["first choice"], "First choice: {value}.", "Who is our first choice?", others=[backup, *others])
    fact("decision", "name", backup, ["backup"], "Backup: {value}.", "Who is our backup?", others=[first, *others])
    turns.append({"user": f"We talked about it. Our first choice is {first}. The backup is {backup}.", "script": ["Good, I have both."]})

    planted, tries = len(turns), 0
    used = {p["city_key"] for p in people}
    while len(turns) < planted + fillers:
        tries += 1
        r = draw()
        s = r["specialties"].split("; ")[0]
        if not s or r["city_key"] in used:
            continue
        got = adapters.run_filter(con, {"specialty": s, "city": r["city"], "state": r["state"]}, 1)
        if got["total"] < (15 if tries < 3000 else 1) or got["total"] > 200:
            continue
        used.add(r["city_key"])
        turns.append({"user": f"Which {s} providers are there in {r['city']}, {r['state']}?",
                      "script": [call("filter_providers", specialty=s, city=r["city"], state=r["state"], limit=50), f"There are {got['total']}. Tell me if you want one of them."]})
    return {"seed": seed, "facts": facts, "turns": turns, "planted": planted}


__all__ = ["make_session", "state", "grade_fact", "line", "near", "name_key"]
