"""Works the answer keys out again on other provider data. The questions stay word for word; only what the data decides is replaced.

`rekey(old index, question)` must give the old key again: that is the test of this file (see ../../rekey.py)."""
from __future__ import annotations

import copy
import json
import re
import sqlite3

from provider_search.data import person, plain
from provider_search.evals import hard
from provider_search.evals.hard import STATES, entries, key_of


def fields_of(template: str, text: str) -> dict | None:
    """'How many {s} in {x}?' and a text made from it -> {'s': ..., 'x': ...}"""
    seen, pattern = set(), ""
    for part in re.split(r"(\{\w\})", template):
        if re.fullmatch(r"\{\w\}", part):
            pattern += f"(?P={part[1]})" if part[1] in seen else f"(?P<{part[1]}>.+?)"
            seen.add(part[1])
        else:
            pattern += re.escape(part)
    m = re.fullmatch(pattern, text)
    return m.groupdict() if m else None


def place(p: str) -> dict:
    city, state = p.rsplit(", ", 1)
    return {"state": state, "city": plain(city)}


def exact(con: sqlite3.Connection, where: dict) -> dict:
    if "phone" not in where:
        return key_of(con, where)
    npis = {r["provider"]: r["npi"] for r in con.execute("select provider, npi from records where id in (select record from phones where phone=?)", (where["phone"],))}
    key: dict = {}
    for r in con.execute("select * from records where id in (select record from phones where phone=?) order by id", (where["phone"],)).fetchall():
        p = key.setdefault(r["provider"], {"npi": npis[r["provider"]], "names": sorted(x[0] for x in con.execute("select distinct name from records where provider=?", (r["provider"],))), "phones": [], "offices": [], "pages": {}})
        p["phones"], p["offices"] = sorted({*p["phones"], *r["phones"].split()}), sorted({*p["offices"], r["office"]})
        for path, page in con.execute("select path, page from sources join documents on id=document where record=?", (r["id"],)):
            p["pages"][path] = sorted({*p["pages"].get(path, []), page})
    return {"providers": key, "count": len(key)}


def opened(con: sqlite3.Connection, q: dict, ask: dict, group: tuple | None) -> tuple[dict, dict | None, str]:
    """-> (what changes in the key, a right answer for the exam, why the question no longer fits or '')."""
    old, text = q["key"], q["text"]
    found = next(((k, f) for k in ("state only", "city only", "last name", "wrong field", "wrong city", "wrong count", "group", "employer") if (f := fields_of(ask[k], text))), None)
    if not found:
        raise ValueError("no template fits")
    kind, f = found
    if kind == "state only":
        state = next(k for k, v in STATES.items() if v == f["p"])
        rs = entries(con, {"name_key": plain(f["x"]), "state": state})
        people = sorted({x["npi"] for x in rs})
        names = {n: [n, *sorted({x["city_key"] for x in rs if x["npi"] == n} - {y["city_key"] for y in rs if y["npi"] != n})] for n in people}
        return {"candidates": names, "allowed": people}, {"status": "unclear", "text": f"There are {len(people)} providers with this name. Which one: " + " or ".join(f"NPI {n}" for n in people) + "?"}, "" if len(people) > 1 and "" not in people else "no longer several people"
    if kind == "city only":
        rs = con.execute(f"select state, count(distinct provider) n from records where state in ({','.join('?' * len(STATES))}) and city_key=? and {hard.EXISTS} group by 1", (*STATES, plain(f["x"]), f["s"])).fetchall()
        return ({"candidates": {x["state"]: [x["state"], STATES[x["state"]]] for x in rs}, "counts": [x["n"] for x in rs]}, {"status": "unclear", "text": "Which state: " + " or ".join(STATES[x["state"]] for x in rs) + "?"}, "" if len(rs) > 1 else "only one state")
    if kind == "last name":
        w, last = place(f["p"]), plain(f["x"])
        rs = [x for x in con.execute("select * from records where state=? and city_key=?", (w["state"], w["city"])) if x["name_key"].split(" ", 1)[-1] == last and person(x["name"])]
        people = {x["npi"]: x for x in rs}
        return ({"candidates": {n: [n, x["name_key"]] for n, x in people.items()}, "allowed": sorted(people), "say": [r"first name|which one|\b" + str(len(people)) + r"\b"]},
                {"status": "unclear", "text": f"There are {len(people)} providers with this last name there. What is the first name?"}, "" if len(people) > 1 else "no longer several people")
    if kind == "wrong field":
        npi, w = old["allowed"][0], place(f["p"])
        true = sorted({x for y in entries(con, {"npi": npi}) for x in y["specialties"].split("; ")})
        phones = sorted({p for x in entries(con, {"npi": npi, **w}) for p in x["phones"].split()})
        fits = true and phones and not any(f["s"][:6] in t for t in true)
        return {"phones": phones, "say": ["|".join(re.escape(t) for t in true)]}, {"status": "found", "text": f"No, the listing says {true[0]}.", "providers": [{"npi": npi, "phone": phones[0]}]} if fits else None, "" if fits else "the assumption is no longer wrong, or the provider is gone"
    if kind == "wrong city":
        cities = sorted({x["city_key"] for x in entries(con, {"npi": old["allowed"][0]})})
        return {"cities": cities}, q["good"], "" if cities and place(f["p"])["city"] not in cities else "the assumption is no longer wrong, or the provider is gone"
    if kind == "wrong count":
        n = key_of(con, {**place(f["p"]), "specialties": [f["s"]]})["count"]
        return {"count_is": n}, {"status": "found", "count": n, "text": f"No, the directories list {n}."}, "" if n and str(n) != f["x"] else "the count in the question is right now"
    rs = entries(con, {**place(f["p"]), "specialties": [f["s"]]})
    if kind == "employer":
        return {"allowed": sorted({x["npi"] for x in rs} - {""})}, q["good"], ""
    documents = {d for d, path in con.execute("select id, path from documents") if any(x in path for x in group[1])}
    inside = sorted({x["npi"] for x in rs if any(d in documents for d, in con.execute("select document from sources where record=?", (x["id"],)))})
    return {"allowed": inside}, {**q["good"], "providers": [{"npi": x} for x in inside[:3]]}, "" if inside and "" not in inside else "nobody in this directory"


def same(a, b) -> bool:
    """Equal, but the order in lists that were made from sets doesn't count."""
    def norm(x):
        if isinstance(x, dict):
            return {k: norm(v) for k, v in sorted(x.items())}
        return sorted((norm(v) for v in x), key=lambda v: json.dumps(v, sort_keys=True)) if isinstance(x, (list, tuple)) else x
    return norm(a) == norm(b)


def rekey(con: sqlite3.Connection, q: dict, side: str = "practice") -> tuple[dict, bool, str]:
    """-> (question with the key of this data, did the key change, why it no longer fits or '')."""
    new = copy.deepcopy(q)
    if q["mode"] != "open":
        new["key"], count = (k := exact(con, q["where"])), len(k["providers"])
        if q["mode"] == "none" and q["ask"] == "accepting":              # the person is there, only the answer isn't printed
            told = any(r["accepting"] or r["footnotes"] for r in entries(con, q["where"]))
            why = "nobody fits" if not count else "it is printed now" if told else ""
        elif q["mode"] == "none":
            why = "somebody fits now" if count else ""
        else:
            why = "nobody fits" if not count else "a provider without NPI" if any(not p["npi"] for p in k["providers"].values()) else ""
        if not why and q["mode"] != "none" and q["ask"] == "phone" and not any(p["phones"] for p in k["providers"].values()):
            why = "no phone number"
    else:
        change, good, why = opened(con, q, hard.ASK[side], hard.GROUPS[side])
        new["key"] = {**q["key"], **change}
        if not same(new["key"], q["key"]) and good:
            new["good"] = good
    changed = not same(new["key"], q["key"])
    return (new if changed else q), changed, why
