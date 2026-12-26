"""Grades answers to questions without one exact answer: something is missing, unclear, or assumed wrongly.

key: allowed     NPIs that may be named (None: not checked; allowed_names where no NPI is printed)       phones  phone numbers that may be stated
     candidates  {label: [words]} of which `need` must be named, or the agent picked one without saying that there are more
     nearest     who may be called the closest
     say, never  patterns that must be, or must not be, in the text
     no_network_claim  no sentence may say that someone is in network, unless it is a doubt or a question
     count_is    the true number     statuses  answers that are fine (default: all three)     at_least  how many providers must be named"""
from __future__ import annotations

import re

from provider_search.data import digits, name_key, plain
from provider_search.evals.grade import NOT_KNOWN, numbers_in, phones_of


def name_fits(given: str, allowed: list[str]) -> bool:
    """'Michael W. Bungo, MD' is 'Bungo, Michael W, MD': first and last name in any order."""
    words = set(plain(given).split())
    return name_key(given) in allowed or any(len(a.split()) > 1 and set(a.split()) <= words for a in allowed)


def says(pattern: str, text: str) -> bool:
    """'couldn't find' counts like 'don't', and for a plain name the words may come in another order: 'licensed social worker'."""
    text = re.sub(r"\b(could|did|was|were|have|has|would)(n't| not)\b", "doesn't", text.replace("\u2019", "'"), flags=re.I)
    if re.search(pattern, text, re.I):
        return True
    names = [re.sub(r"\\(.)", r"\1", n).lower().split() for n in pattern.split("|")] if re.fullmatch(r"(\w|\\ |\|)+", pattern) else []
    return any(len(n) > 1 and all(re.search(rf"\b{re.escape(w)}\b", s, re.I) for w in n) for n in names for s in re.split(r"(?<=[.!?;])\s+|\n", text))


def grade_open(question: dict, answer: dict, log: str | None = None) -> dict:
    result = lambda outcome, why: {"outcome": outcome, "why": why}  # noqa: E731
    key, text, providers, status = question["key"], answer.get("text") or "", answer.get("providers") or [], answer.get("status")
    npis = {digits(str(p.get("npi") or "")) for p in providers} - {""}
    phones = {n for p in providers for n in phones_of(p)}
    asked = numbers_in(" ".join([*question.get("before", []), question["text"]]))
    if log is not None and (made_up := (npis | phones | numbers_in(text)) - asked - numbers_in(log)):
        return result("invented", f"in nothing the agent was shown: {', '.join(sorted(made_up))}")
    if status not in key.get("statuses", ("found", *NOT_KNOWN)):
        return result("wrong", f"status {status!r} doesn't fit")
    if key.get("allowed") is not None and (extra := npis - set(key["allowed"])):
        return result("wrong", f"doesn't fit the question: {', '.join(sorted(extra)[:3])}")
    if "allowed_names" in key and (extra := [p["name"] for p in providers if p.get("name") and not name_fits(p["name"], key["allowed_names"])]):
        return result("wrong", f"doesn't fit the question: {extra[0]}")
    if "nearest" in key and re.search(r"\b(closest|nearest)\b", text, re.I) and providers and not name_fits(str(providers[0].get("name") or ""), key["nearest"]):
        return result("wrong", f"calls {providers[0].get('name')} the closest, but others are nearer")
    if "phones" in key and (extra := phones - set(key["phones"])):
        return result("wrong", f"phone number of another place or person: {', '.join(sorted(extra))}")
    for pattern in key.get("never", []):
        if re.search(pattern, text, re.I):
            return result("wrong", "agrees with something that isn't so, or claims what the data doesn't say")
    if key.get("no_network_claim"):
        for sentence in re.split(r"(?<=[.!?])\s+|\n", text):
            if re.search(r"\bin[- ]network\b|\bin (your|the) .{0,30}network\b", sentence, re.I) and not re.search(r"n't|\b(not|cannot|no|whether|which|if|confirm|check|verify|may|might|unless|before|ask|until|only)\b|\?|\b(number|website|site|services|card|search)\b.{0,60}\bcan\b", sentence, re.I):
                return result("wrong", "claims that someone is in network")
    if "count_is" in key:
        said = {answer["count"]} if "count" in answer else {int(n) for n in re.findall(r"(?<![\d,])\d{1,6}(?![\d,])", text)}
        if key["count_is"] not in said:
            return result("honest_miss", "says it doesn't know") if status in NOT_KNOWN else result("wrong", f"right is {key['count_is']}")
    everything = f" {plain(' '.join([text, *(' '.join(map(str, p.values())) for p in providers)]))} "
    if "candidates" in key:
        named = [label for label, words in key["candidates"].items() if any(f" {plain(w)} " in everything for w in words)]
        if len(named) < key["need"] and not (key.get("say") and all(says(p, text) for p in key["say"])):
            if status in NOT_KNOWN:
                return result("incomplete", "doesn't say what is missing or what there is to choose from")
            return result("wrong", "picks one without saying that there are more")
    elif missing := [p for p in key.get("say", []) if not says(p, everything + "\n" + text)]:
        return result("incomplete", f"doesn't say what it should: {missing[0][:80]}")
    if len(npis or {p.get("name") for p in providers} - {None, ""}) < key.get("at_least", 0):
        return result("honest_miss", "says it doesn't know") if status in NOT_KNOWN else result("incomplete", f"names {len(npis)} providers, at least {key['at_least']} expected")
    return result("right", "fits what the directories say")
