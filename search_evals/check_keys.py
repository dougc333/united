"""Check the answer keys against the printed rows in providers.db, without the index.  bin/py search_evals/check_keys.py"""
import json
import re

from provider_search.data import HOME, SOURCES, phones_in, plain, read_only

qs = json.loads((HOME / "questions/questions.json").read_text())["questions"] + (json.loads(T.read_text())["questions"] if (T := HOME / "held_out/test-200.json").exists() else [])
raw = [read_only(p) for p in SOURCES]
squeeze = lambda s: re.sub(r"[^a-z]", "", re.split(r"\s/\s", s)[0].lower())  # noqa: E731
bad, checked = [], 0
for q in qs:                                       # by NPI: phones and pages
    for p in q["key"]["providers"].values():
        rows = [r for c in raw for r in c.execute("select path, page, phone from rows where npi=? and problems=''", (p["npi"],))]
        pages = {(r["path"], r["page"]) for r in rows}
        phones = {x for r in rows for x in phones_in(r["phone"])}
        checked += 1
        if not set(p["phones"]) <= phones or not {(a, b) for a, bs in p["pages"].items() for b in bs} <= pages:
            bad.append((q["id"], p["npi"]))
lists = [q for q in qs if "city" in q["where"] and "specialties" in q["where"]]
wanted = {(q["where"]["state"], q["where"]["city"]): {} for q in lists}
for c in raw:                                      # one pass over all rows for the lists
    for r in c.execute("select state, city, specialty, npi, accepting from rows where problems='' and state<>''"):
        place = wanted.get((r["state"], plain(r["city"])))
        if place is not None:
            place.setdefault(squeeze(r["specialty"]), set()).add((r["npi"], r["accepting"] == "Accepting New Patients"))
for q in lists:
    w = q["where"]
    found = set().union(*(wanted[w["state"], w["city"]].get(s.replace(" ", ""), set()) for s in w["specialties"]))
    npis = {n for n, yes in found if yes or "accepting" not in w}
    if npis != {p["npi"] for p in q["key"]["providers"].values()}:
        bad.append((q["id"], len(npis), q["key"]["count"]))
print(f"{checked} providers in the keys and {len(lists)} lists checked; mistakes: {bad or 'none'}")
