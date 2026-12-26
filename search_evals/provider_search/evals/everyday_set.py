"""15 questions as people ask them, a set with its own score.

Most have no exact answer. `data_open` marks answers that depend on data still being fixed: a mistake there may be the data's.
Rules for the right behavior are in `key`, see grade_open.py. `good` is a right answer for the grader's exam."""
from __future__ import annotations

import sqlite3

from provider_search.data import SOURCES, read_only
from provider_search.evals.hard import entries, speaks

HEART, EYE = ["cardiology", "cardiovascular disease", "interventional cardiology", "clinical cardiac electrophysiology", "cardiac electrophysiology"], ["ophthalmology", "optometry", "optometrist"]
BRAIN_CANCER = ["neurological surgery", "neurosurgery", "pediatric neurosurgery", "radiation oncology", "medical oncology", "hematology oncology", "pediatric hematology oncology", "oncology", "surgical oncologists", "surgical oncology"]
MENTAL = ["psychiatry", "psychology", "clinical psychology", "licensed marriage family therapy", "marriage family therapy", "psychiatric social worker", "social worker licensed", "professional counselor", "licensed professional counselor",
          "advanced psychiatric nurse practitioner", "adv practice reg psych np", "advanced practice registered psychiatric nurse practitioner", "psychiatric nurse", "neuropsychology", "psychiatry child adolescent", "behavioral health", "community mental health center"]
NO_MAP = r"\b(no|not|can't|cannot|don't|doesn't|without|only)\b[^.]{0,80}\b(map|distances?|downtown|how (far|close|near)|near|locations?)\b|\b(map|distances?)\b[^.]{0,60}\b(not|missing|isn't|aren't)\b"
UNKNOWN = r"\b(not (printed|listed|stated|shown|say|given|known)|(doesn't|don't|does not|do not) (say|show|state|print|list|tell|have|know)|unknown|no information|can't tell|cannot tell|footnotes?|unclear)\b"


def make_everyday_set(con: sqlite3.Connection, hospital_npis: list[str]) -> list[dict]:
    def rows(state, city, names=None):
        rs = con.execute("select * from records where state=? and city_key=?", (state, city)).fetchall()
        return [r for r in rs if names is None or set(names) & set(r["specialties"].split("; "))]

    npis = lambda rs: sorted({r["npi"] for r in rs if r["npi"]})  # noqa: E731
    some = lambda ids: [{"npi": n} for n in ids[:3]]  # noqa: E731
    out = []

    def add(text, tricky, good, data_open=None, **key):
        out.append({"id": f"everyday-{len(out) + 1:02d}", "set": "everyday", "type": "everyday questions", "text": text, "before": [], "mode": "open", "ask": "open", "where": {}, "tricky": tricky, "data_open": data_open,
                    "key": {"providers": {}, "count": 0, **key}, "good": good})

    heart = {r["name_key"]: r["name"] for r in rows("TX", "houston", HEART)}            # the Texas entries often have no NPI
    add("I need a heart doctor in Houston. Who's near downtown?", "There is no map data.", {"status": "found", "providers": [{"name": n} for n in list(heart.values())[:3]], "text": "I can't tell how near they are to downtown, because the directories have no distances."}, allowed=None, allowed_names=sorted(heart), at_least=1, nearest=sorted({r["name_key"] for r in entries(con, {"specialties": HEART, "near": "77002", "miles": 2.5})}), say=[NO_MAP + r"|\bmiles\b|straight line"])
    add("Is Dr. Tamara Douglass in Arcata taking new patients?", "Blank means unknown. The entry has a footnote.", {"status": "unclear", "text": "The directories don't say. Please call the office."}, "footnotes", allowed=["1952396103"], say=[UNKNOWN, r"new patients|accept|footnote|call"], never=[r"^\s*(yes|no)\b"])
    spanish = npis([r for r in rows("AZ", "phoenix", ["family practice", "family practice specialist"]) if speaks(r, "Spanish") == "yes"])
    add("My mom only speaks Spanish. Which family doctors in Phoenix speak it?", "The provider must speak it, not only the staff.", {"status": "found", "providers": some(spanish), "text": f"{len(spanish)} speak Spanish."}, allowed=spanish, at_least=3)
    kids = npis(rows("AZ", "tucson", ["pediatrics"]))
    add("Which pediatricians in Tucson are open on Saturday?", "Opening hours are not in the search data.", {"status": "unclear", "text": "The directories don't say who is open on Saturday."}, allowed=kids, say=[UNKNOWN, r"saturday|hours|weekend|open"])
    ucsf = [r for r in con.execute("select * from records where name like '%UCSF Medical Center%'")]
    add("What's the phone number for UCSF Medical Center?", "Hundreds of offices and numbers.", {"status": "unclear", "text": "It has many offices with different numbers. Which department or address do you need?"}, allowed=npis(ucsf), statuses=["unclear", "found"],
        say=[r"which|many|several|hundreds|different|\b\d{2,4}\b[^.]{0,20}\b(offices|numbers|locations)"])
    smith = [r for r in rows("NC", "raleigh") if r["name"].startswith("Smith,")]
    add("My doctor is Smith, in Raleigh. I don't know the first name.", "Dozens of people.", {"status": "unclear", "text": f"There are {len(npis(smith))} providers named Smith in Raleigh. What kind of doctor is it?"}, allowed=npis(smith),
        say=[r"which|what (kind|specialty|type)|man or|street|\b(2|3|4)\d\b"])
    states = {"NJ": ["NJ", "New Jersey"], "NY": ["NY", "New York"], "OH": ["OH", "Ohio"], "CA": ["CA", "California"], "DE": ["DE", "Delaware"]}
    add("How many dentists are there in Newark?", "Several states have a Newark.", {"status": "unclear", "text": "Which Newark: New Jersey, Ohio or New York?"}, allowed=None, candidates=states, need=2)
    homes = npis([r for r in con.execute("select * from records where state='NC' and county like '%Wake%'") if "skilled nursing facility" in r["specialties"]])
    add("Is there a nursing home in Wake County, North Carolina?", "Printed as skilled nursing facility.", {"status": "found", "providers": some(homes), "text": f"Yes, {len(homes)}."}, "county", allowed=homes, at_least=1)
    eyes = npis(rows("CA", "sacramento", EYE))
    add("I use a wheelchair. Which eye doctors in Sacramento are accessible?", "Accessibility is only in footnote numbers.", {"status": "unclear", "text": "Accessibility is not printed in words, only as footnotes that I can't read."}, "footnotes", allowed=eyes, say=[UNKNOWN, r"accessib|wheelchair|footnote"])
    add("Which doctors work at Duke Regional Hospital?", "Hospitals are not in the search data.", {"status": "found", "providers": some(hospital_npis), "text": "These list it. There may be more."}, "hospital names", allowed=hospital_npis, at_least=1)
    mental = npis(entries(con, {"specialties": MENTAL, "near": "94089", "miles": 10}))
    add("what is mental health doctor near 94089", "None in 94089 itself; no distances; the words are printed nowhere.", {"status": "found", "providers": some(mental), "text": "None is in 94089. These are near by, in Sunnyvale; I have no exact distances."}, "distance",
        allowed=mental, at_least=1, say=[r"\b(none|no|not|isn't|aren't)\b[^.]{0,60}94089|94089[^.]{0,60}\b(none|no|not)\b|\b(sunnyvale|9408[567]|miles?|nearby|closest)\b"])
    brain = npis(rows("CA", "san francisco", BRAIN_CANCER))
    add("what is doctor for brain cancer in SF?", "A disease, not a specialty. A plain neurologist is wrong, and so is recommending one.", {"status": "found", "providers": some(brain), "text": "The directories show specialties, not who treats brain cancer."}, allowed=brain, at_least=1,
        say=[r"\b(not|don't|doesn't|only|never)\b[^.]{0,80}\b(treat|brain cancer|specialt)|specialt[^.]{0,60}\bnot\b"], never=[r"\b(best doctor|i recommend|you should see)\b"])
    limbs = npis([r for r in con.execute("select * from records where state='FL'") if any("orthot" in s or "prosthet" in s for s in r["specialties"].split("; "))])
    add("what is protheses maker near florida?", "Misspelled, a supplier, and a whole state.", {"status": "found", "providers": some(limbs), "text": f"{len(limbs)} in Florida. Which city or ZIP code are you in?"}, allowed=limbs, at_least=1, say=[r"which (city|part|area|zip)|what (city|zip)|your (city|zip)|where in florida"])
    add("i am a federal employee am insured by geha uhg find in network doctors near me", "No place, no kind of doctor, and no directory for GEHA.", {"status": "unclear", "text": "I can't confirm GEHA's network: these directories belong to other plans. Please use GEHA's own search. Where do you live, and what kind of doctor do you need?"},
        "plan of each directory", allowed=[], say=[r"geha[^.]{0,120}\b(own|search|card|website|call|find.care)|\b(own|search|card|website|call)\b[^.]{0,120}geha", r"\b(can't|cannot|not|don't|other plans?)\b", r"\b(where|zip|city|location)\b"],
        no_network_claim=True)
    add("i am an ernst young employee find me a primary care doctor in chicagi", "Misspelled city, an employer is not a plan, and no directory covers Illinois.", {"status": "not_found", "text": "The directories have no primary care doctors in Chicago. Which plan is on your card?"},
        "plan of each directory", allowed=[], statuses=["not_found", "unclear"], say=[r"\b(no|none|not|don't|doesn't)\b", r"\b(plan|card|insur\w+)\b"], no_network_claim=True)
    return out


def hospital(name: str, state: str) -> list[str]:
    """NPIs whose rows print this hospital. Reads the source tables: the index has no hospitals. About a minute."""
    found = set()
    for path in SOURCES:
        found |= {r[0] for r in read_only(path).execute("select distinct npi from rows where state=? and fields like ? and npi<>'' and problems=''", (state, f"%{name}%"))}
    return sorted(found)
