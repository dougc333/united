"""A stand-in for the model: fixed rules, no model call, no cost. It lets the front end and the evals run before there is a yes for a real model.

The rules were written by the author of the practice questions and fit their wording, so its score says nothing about a real model."""
from __future__ import annotations

import re

from provider_search.agent.protocol import format_call
from provider_search.data import phones_in, plain, specialty_key
from provider_search.pipelines.everyday import translate

PLACE = re.compile(r".*\bin ([^,?]+), ([A-Z]{2})\b")
ROW = re.compile(r"^NPI (\d{10}|not printed) \| ([^|]+) \| ([^|]*) \| (.*), ([A-Z]{2}) (\d{5})\S* \| phone ([^|]*) \| accepting new patients: ([^|]*?)(?: \| [\d.]+ miles away)?(?: \| speaks: [^|]*?)?(?: \| (\S+) page (\d+)(?: \| plan: .*)?)?$", re.M)


def rows(text: str) -> list[dict]:
    keys = ("npi", "name", "specialty", "address", "state", "zip", "phone", "accepting", "path", "page")
    return [dict(zip(keys, (x.strip() for x in m))) for m in ROW.findall(text)]


def answer(status: str, text: str, found: list[dict] = (), fields: tuple = ("npi", "name", "phone"), **more) -> str:
    providers = [{k: r[k].split(", ")[0] if k == "phone" else r[k] for k in fields if r[k] and r[k] != "not printed"} for r in found]
    sources = [{"path": p, "page": int(n)} for p, n in dict.fromkeys((r["path"], r["page"]) for r in found if r["path"])]
    return format_call("answer", {"status": status, "text": text, **({"providers": providers} if providers else {}), **({"sources": sources} if sources else {}), **more})


class Rules:
    """Decides from the last question and the tool results after it."""
    def __call__(self, messages: list[dict]) -> str:
        at = max(i for i, m in enumerate(messages) if m["role"] == "user" and not m["content"].startswith(("Tool ", "[")))
        ask, after = messages[at]["content"], [m["content"] for m in messages[at + 1:] if m["role"] == "user"]
        place, npi, phone = PLACE.search(ask), re.search(r"(?<!\d)[12]\d{9}(?!\d)", ask), phones_in(ask)
        if npi:
            if not after:
                return format_call("get_provider", {"npi": npi.group()}, "Looking up the NPI.")
            found = rows(after[-1])
            return answer("found", found[0]["name"], found, ("npi", "name", "address", "zip")) if found else answer("not_found", "This NPI is in none of the directories.")
        if phone:
            if not after:
                return format_call("search_providers", {"text": ask}, "Searching the phone number.")
            found = rows(after[-1])
            return answer("found", "; ".join(dict.fromkeys(r["name"] for r in found)), found, ("npi", "name")) if found else answer("not_found", "This number is in none of the directories.")
        many = re.match(r"(?:List all|Which|How many different) (.+?) providers", ask)
        rest, everyday = translate(ask)
        tongue = re.search(r"^Which (.+) providers in (.+), ([A-Z]{2}) speak (\w+) themselves", ask)
        if tongue and '"language"' in messages[0]["content"]:
            if not after:
                return format_call("filter_providers", {"specialty": specialty_key(tongue.group(1)), "city": tongue.group(2), "state": tongue.group(3), "language": tongue.group(4), "limit": 500})
            found = rows(after[0])
            if len(after) == 1 and found:
                return format_call("get_provider", {"npi": found[0]["npi"]})
            return answer("found", f"{len({r['npi'] for r in found})} speak {tongue.group(4)}.", found + rows(after[-1])[:1], ("npi", "name")) if found else answer("not_found", "None is listed.")
        near = re.search(r"(?:within (\d+) miles of|near) (?:ZIP code )?(\d{5})\b", ask)
        if near and "near_zip" in messages[0]["content"] and (many or everyday):
            names = [specialty_key(re.sub("^different ", "", many.group(1)))] if many else everyday
            lists = [m for m in after if m.startswith("Tool filter_providers")]
            if lists and (found := rows(lists[-1])):
                total = int(re.match(r"Tool \w+ returned: (\d+)", lists[-1]).group(1))
                if ask.startswith("How many"):
                    return answer("found", f"{total} providers.", count=total)
                if len(after) == len(lists):
                    return format_call("get_provider", {"npi": found[0]["npi"]}, "The list has no pages, so I look up where the first one is printed.")
                sources = rows(after[-1])[:1]
                return answer("found", f"{total} providers.", (found[:1] if everyday and not many else found) + [r | {"phone": found[0]["phone"]} for r in sources], ("npi", "name"))
            if len(lists) < len(names):
                return format_call("filter_providers", {"specialty": names[len(lists)], "near_zip": near.group(2), "miles": int(near.group(1) or 10), "limit": 500}, "Asking for the exact list nearby.")
            return answer("not_found", "None is listed near there.")
        if place and (many or everyday):
            lists = [m for m in after if m.startswith("Tool filter_providers")]
            tried = len(lists)
            names = [specialty_key(many.group(1))] if many else everyday
            if tried and (found := rows(lists[-1])):
                total = int(re.match(r"Tool \w+ returned: (\d+)", lists[-1]).group(1))
                if ask.startswith("How many"):
                    return answer("found", f"{total} providers.", count=total)
                if len(after) == len(lists):
                    return format_call("get_provider", {"npi": found[0]["npi"]}, "The list has no pages, so I look up where the first one is printed.")
                here = [r for r in rows(after[-1]) if plain(r["address"]).endswith(plain(place.group(1))) and r["state"] == place.group(2)][:1]
                return answer("found", f"{total} providers.", here + found, ("npi", "name"))
            if tried < len(names):
                fields = {"specialty": names[tried], "city": place.group(1).strip(), "state": place.group(2), "limit": 500}
                if "accept" in ask:
                    fields["accepting"] = "yes"
                return format_call("filter_providers", fields, "Asking for the exact list.")
            return answer("not_found", "None is listed there.")
        if not after:
            return format_call("search_providers", {"text": ask, "limit": 10}, "Searching the name.")
        found = rows(after[-1])
        if "Which providers have that name" in ask:
            name = set(plain(re.search(r"looking for (.+?)\. Which", ask).group(1)).split())
            found = [r for r in found if name <= set(plain(r["name"]).split())]
            return answer("found", f"{len({r['npi'] for r in found})} providers have this name.", found, ("npi", "name")) if found else answer("not_found", "Nobody has this name.")
        if place:
            found = [r for r in found if plain(r["address"]).endswith(plain(place.group(1))) and r["state"] == place.group(2)]
        found = found[:1]
        if not found:
            return answer("not_found", "The directories don't list this person there.")
        if "accepting" in ask:
            return answer("found", f"Accepting new patients: {found[0]['accepting']}.", found) if found[0]["accepting"] != "not printed" else answer("not_found", "The directories don't say.")
        field = "address" if "address" in ask else "phone"
        return answer("found", found[0][field], found, ("npi", "name", field, "zip") if field == "address" else ("npi", "name", field))
