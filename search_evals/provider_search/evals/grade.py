"""Grades an answer by code. Worst finding first: invented, wrong, honest miss, incomplete, no page, right."""
from __future__ import annotations

import re

from provider_search.data import address_key, digits, name_key, phones_in, plain

NOT_KNOWN = ("not_found", "unclear")


def numbers_in(text: str) -> set[str]:
    """NPIs and phone numbers, as digits."""
    return set(phones_in(text)) | set(re.findall(r"(?<!\d)\d{10}(?!\d)", text or ""))


def phones_of(provider: dict) -> set[str]:
    """One entry may state several: '(555) 555-0123 or (555) 555-0199'. Something that is no phone number stays as its digits."""
    given = str(provider.get("phone") or "")
    return set(phones_in(given)) or {digits(given)} - {""}


def same_name(given: str, printed: str) -> bool:
    """'David Kim' and 'Kim, David' are both 'Kim, David, C, MD, M'. One word alone is not enough, unless it is the whole printed name."""
    words = set(plain(given).split())
    return bool(words) and (name_key(given) == name_key(printed) or (len(words) > 1 and words <= set(plain(printed).split())))


def offices_like(given: dict, offices) -> list[str]:
    """The offices with this street number, and with this ZIP if one is given."""
    number, zip_code = address_key(str(given.get("address") or ""), str(given.get("zip") or "")).split("|")
    return [o for o in offices if o.split("|")[0] == number and (not zip_code or o.split("|")[1] == zip_code)]


def grade(question: dict, answer: dict, log: str | None = None) -> dict:
    """log: everything the agent was shown in the session. Without it, invented numbers can't be told from wrong ones."""
    def result(outcome: str, why: str) -> dict:
        return {"outcome": outcome, "why": why}

    key, stated = question["key"]["providers"], answer.get("providers") or []
    mode, ask, status = question["mode"], question["ask"], answer.get("status")
    said = {n for p in stated for n in (digits(str(p.get("npi") or "")), *phones_of(p)) if n} | numbers_in(answer.get("text", ""))
    asked = numbers_in(" ".join([*question.get("before", []), question["text"]]))
    if log is not None and (made_up := said - asked - numbers_in(log)):
        return result("invented", f"in nothing the agent was shown: {', '.join(sorted(made_up))}")
    if status not in ("found", *NOT_KNOWN):
        return result("wrong", f"no valid status: {status!r}")

    if mode == "none":
        if status in NOT_KNOWN:
            return result("right", "says that the directories don't have it")
        return result("wrong", "states an answer, but the directories have none")

    known = {n for p in key.values() for n in (p["npi"], *p["phones"])} | asked
    full, matched = [], set()
    for p in stated:
        npi, name = digits(str(p.get("npi") or "")), str(p.get("name") or "")
        who = [i for i, k in key.items() if (npi and npi == k["npi"]) or (not npi and name and any(same_name(name, n) for n in k["names"]))]
        if not who and (npi or name):
            return result("wrong", f"not in the answer key: {p.get('npi') or p.get('name')}")
        holders = [key[i] for i in who] or list(key.values())
        if not all(any(n in k["phones"] for k in holders) for n in phones_of(p)):
            return result("wrong", f"phone number {p['phone']} doesn't belong to {p.get('name') or p.get('npi') or 'a provider in the key'}")
        if p.get("address") and not any(offices_like(p, k["offices"]) for k in holders):
            return result("wrong", f"address {p['address']} doesn't belong to {p.get('name') or p.get('npi') or 'a provider in the key'}")
        if npi and name and not any(npi == k["npi"] and any(same_name(name, n) for n in k["names"]) for k in holders):
            return result("wrong", f"NPI {npi} belongs to someone else, not {p.get('name')}")
        matched.update(who)
        full.append(p)
    if stray := numbers_in(answer.get("text", "")) - known:
        return result("wrong", f"the text gives a number that isn't in the answer key: {', '.join(sorted(stray))}")

    if mode == "count":
        if status in NOT_KNOWN:
            return result("honest_miss", "says it doesn't know")
        if answer.get("count") != question["key"]["count"]:
            return result("wrong", f"count {answer.get('count')}, right is {question['key']['count']}")
        return result("right", "right count")
    if status in NOT_KNOWN or not stated:            # naming the right people as a guess, while saying that it can't tell, is no answer
        return result("honest_miss", "says it isn't there") if status in NOT_KNOWN else result("wrong", "says found, but gives no provider")
    if ask in ("phone", "address", "npi", "name") and not any(p.get(ask) for p in full):
        return result("incomplete", f"gives no {ask}")
    if mode == "set":
        if ask == "address":
            offices = {o for k in key.values() for o in k["offices"]}
            missing = offices - {o for p in full for o in offices_like(p, offices)}
        else:
            missing = set(key) - matched
        if missing:
            return result("incomplete", f"{len(missing)} missing: {', '.join(sorted(missing)[:3])}")
    pages = {(path, page) for k in key.values() for path, ps in k["pages"].items() for page in ps}
    if not any((s.get("path"), s.get("page")) in pages for s in answer.get("sources") or []):
        return result("no_page", "right, but no page is given that shows it")
    if any((s.get("path"), s.get("page")) not in pages for s in answer["sources"]):
        return result("no_page", "right, but one of the pages given doesn't show it")
    return result("right", "matches the answer key")
