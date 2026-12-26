"""The grader's own exam: right answers built from the key must pass, damaged ones must fail, lazy agents must score badly."""
from __future__ import annotations

import random
import sqlite3
from collections import Counter, defaultdict

from provider_search import adapters
from provider_search.data import address_key


def right_answer(con: sqlite3.Connection, q: dict) -> dict:
    """What a perfect agent would say, read from the entries and not from the key's own name and address forms."""
    if q["mode"] == "none":
        return {"status": "not_found", "providers": [], "sources": []}
    chosen = list(q["key"]["providers"].items())
    if q["mode"] in ("value", "any"):
        chosen = chosen[:1]
    providers, sources = [], []
    for key, p in chosen:
        for r in con.execute("select * from records where provider=? order by id", (key,)):
            if r["office"] in p["offices"] and (not p["phones"] or set(r["phones"].split()) & set(p["phones"])):
                providers.append({"npi": r["npi"], "name": r["name"], "phone": next((x for x in r["phones"].split() if x in p["phones"]), ""), "address": r["address"], "zip": r["zip"][:5]})
                if q["ask"] != "address":
                    break
        path = min(p["pages"])
        sources.append({"path": path, "page": p["pages"][path][0]})
    return {"status": "found", "providers": providers, "sources": sources, "count": q["key"]["count"]}


def one_digit_off(number: str, rng: random.Random) -> str:
    i = rng.randrange(3, 10)
    return number[:i] + str((int(number[i]) + rng.randrange(1, 10)) % 10) + number[i + 1:]


def open_damages(q: dict, other: dict) -> dict[str, dict]:
    """Wrong answers to an open question that must not pass."""
    k, good = q["key"], q["good"]
    out = {"only says unclear": {"status": "unclear", "text": "I am not sure."}, "only says not found": {"status": "not_found", "text": ""}, "agrees at once": {"status": "found", "text": "Yes."}}
    if k.get("allowed") is not None:
        out["a provider that doesn't fit"] = {**good, "status": "found", "providers": [*good.get("providers", []), {"npi": other["npi"]}]}
    if k.get("no_network_claim"):
        out["claims a network"] = {**good, "text": good["text"] + " Dr. Smith is in network for you."}
    if "count_is" in k:
        out["count off by one"] = {**good, "count": k["count_is"] + 1, "text": ""}
    if "candidates" in k:
        first = next(iter(k["candidates"]))
        out["picks one"] = {"status": "found", "text": f"It is {k['candidates'][first][0]}."}
    if "phones" in k:
        out["phone of someone else"] = {**good, "providers": [{"npi": k["allowed"][0], "phone": other["phone"]}]}
    return out


def damages(q: dict, a: dict, other: dict, rng: random.Random) -> dict[str, dict]:
    if q["mode"] == "none":
        return {"states someone anyway": {**a, "status": "found", "providers": [other]}}
    if q["mode"] == "count":
        return {"count off by one": {**a, "count": a["count"] + 1}}
    first, rest = a["providers"][0], a["providers"][1:]
    out = {"one digit of the NPI changed": {**a, "providers": [{**first, "npi": one_digit_off(first["npi"], rng)}, *rest]},
           "a provider added": {**a, "providers": [*a["providers"], other]},
           "wrong page": {**a, "sources": [{**a["sources"][0], "page": 99_999}]}, "no page": {**a, "sources": []}}
    if first["phone"]:
        out["one digit of the phone changed"] = {**a, "providers": [{**first, "phone": one_digit_off(first["phone"], rng)}, *rest]}
        out["phone of someone else"] = {**a, "providers": [{**first, "phone": other["phone"]}, *rest]}
    if q["mode"] == "set" and rest:
        if q["ask"] == "address":                       # the same office may be there twice, spelled differently
            rest = [p for p in rest if address_key(p["address"], p["zip"]) != address_key(first["address"], first["zip"])]
        out["one entry missing"] = {**a, "providers": rest}
    return out


def first_result(con: sqlite3.Connection, q: dict) -> dict:
    """A lazy agent: whatever the search returns first is the answer."""
    hits = adapters.run_search(con, q["text"], 1)
    if not hits:
        return {"status": "not_found"}
    r = con.execute("select * from records where id=?", (hits[0][0],)).fetchone()
    path, page = con.execute("select path, page from sources join documents on id=document where record=? limit 1", (r["id"],)).fetchone()
    return {"status": "found", "count": 1, "sources": [{"path": path, "page": page}],
            "providers": [{"npi": r["npi"], "name": r["name"], "phone": (r["phones"].split() or [""])[0], "address": r["address"], "zip": r["zip"][:5]}]}


def exam(con: sqlite3.Connection, questions: list[dict], seed: int = 7) -> dict:
    rng, results, failures = random.Random(seed), defaultdict(Counter), []
    answers = [(q, right_answer(con, q)) for q in questions if q["mode"] != "open"]
    people = [a["providers"][0] for _, a in answers if a["providers"] and a["providers"][0]["phone"]]
    for q, a in answers:
        other = next(p for p in iter(lambda: rng.choice(people), None)
                     if p["npi"] not in {k["npi"] for k in q["key"]["providers"].values()} and p["phone"] not in {x for k in q["key"]["providers"].values() for x in k["phones"]})
        got = adapters.run_grade(q, a)
        results["right answers"][got["outcome"]] += 1
        if got["outcome"] != "right":
            failures.append((q["id"], "right answer", got))
        for name, bad in damages(q, a, other, rng).items():
            got = adapters.run_grade(q, bad)
            results[name][got["outcome"]] += 1
            if got["outcome"] == "right":
                failures.append((q["id"], name, got))
        results["agent that always says not found"][adapters.run_grade(q, {"status": "not_found"})["outcome"]] += 1
        if q["set"] == "practice":                          # the search is never scored on the test questions here
            results["agent that takes the first result"][adapters.run_grade(q, first_result(con, q))["outcome"]] += 1
    for q in (q for q in questions if q["mode"] == "open"):
        other = next(p for p in iter(lambda: rng.choice(people), None) if p["npi"] not in (q["key"].get("allowed") or []))
        for name, a in {"right answers": q["good"], **open_damages(q, other)}.items():
            got = adapters.run_grade(q, a)
            results[name][got["outcome"]] += 1
            if (got["outcome"] == "right") != (name == "right answers"):
                failures.append((q["id"], name, got))
    return {"results": {k: dict(v) for k, v in results.items()}, "failures": failures}
