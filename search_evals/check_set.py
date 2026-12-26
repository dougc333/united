"""Checks the answer keys of a question set against the printed rows in providers.db, without the index. Prints counts only, never a question.
bin/py search_evals/check_set.py hard | everyday | more | held"""
import gzip
import json
import re
import sys
from collections import Counter, defaultdict

from make_sets import HELD
from provider_search.data import HOME, SOURCES, phones_in, plain, read_only
from provider_search.pipelines.distance import within

ACCEPTING = {"yes": ("Accepting New Patients",), "no": ("Does Not Accept New Patients", "Not Accepting New Patients", "Accepting Existing Patients Only", "Accepting Existing Patients")}
squeeze = lambda s: re.sub(r"[^a-z]", "", s.lower())  # noqa: E731


def load(which: str) -> list[dict]:
    return json.loads(gzip.decompress(HELD.read_bytes()) if which == "held" else (HOME / f"questions/{which}.json").read_text())["questions"]


def check(questions: list[dict]) -> tuple[Counter, Counter]:
    raw, checked, bad = [read_only(p) for p in SOURCES], Counter(), Counter()
    for q in questions:                                # phones and pages, by NPI
        for p in q["key"]["providers"].values():
            rows = [r for c in raw for r in c.execute("select path, page, phone from rows where npi=? and problems=''", (p["npi"],))]
            ok = set(p["phones"]) <= {x for r in rows for x in phones_in(r["phone"])} and {(a, b) for a, bs in p["pages"].items() for b in bs} <= {(r["path"], r["page"]) for r in rows}
            checked["phones and pages"] += 1
            bad["phones and pages"] += not ok
    lists = [(q, within(q["where"]["near"], q["where"]["miles"]) if "near" in q["where"] else None) for q in questions if "specialties" in q["where"]]
    wanted, found = defaultdict(list), defaultdict(set)
    for i, (q, _) in enumerate(lists):
        for s in q["where"]["specialties"]:
            wanted[squeeze(s)].append(i)
    for c in raw:                                      # one pass over all rows
        for r in c.execute("select state, city, zip, specialty, npi, accepting, fields from rows where problems='' and state<>''"):
            for i in wanted.get(squeeze(re.split(r"\s/\s", r["specialty"])[0]), ()):
                w, zips = lists[i][0]["where"], lists[i][1]
                if r["zip"][:5] not in zips if zips is not None else (r["state"], plain(r["city"])) != (w["state"], w["city"]):
                    continue
                if ("zip" in w and r["zip"][:5] != w["zip"]) or ("accepting" in w and r["accepting"] not in ACCEPTING[w["accepting"]]) or ("language" in w and w["language"] not in str(json.loads(r["fields"]).get("languages"))):
                    continue
                found[i].add(r["npi"])
    for i, (q, _) in enumerate(lists):
        checked["lists"] += 1
        bad["lists"] += found[i] != {p["npi"] for p in q["key"]["providers"].values()}
        if found[i] != {p["npi"] for p in q["key"]["providers"].values()} and q["set"] == "practice":
            print(q["id"], len(found[i]), q["key"]["count"], q["where"])
    return checked, bad


if __name__ == "__main__":
    checked, bad = check(load(sys.argv[1]))
    print({k: f"{checked[k] - bad[k]} of {checked[k]} agree with the printed rows" for k in checked})
