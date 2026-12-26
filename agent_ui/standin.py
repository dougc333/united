"""A stand-in for the model: fixed rules, no model. It sees only what the agent's loop sends it, like a real model, and answers in the same format.

It knows a few kinds of question. Its answers show that the loop, the tools and the page work; they say nothing about how good a real model is."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from provider_search.agent.compaction import KEPT, NOTES, OWN, is_tool_result
from provider_search.agent.protocol import format_call, parse
from provider_search.data import digits, phones_in, plain
from provider_search.pipelines.everyday import translate

STATES = dict(zip("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split(), (
    "Alabama,Alaska,Arizona,Arkansas,California,Colorado,Connecticut,Delaware,District of Columbia,Florida,Georgia,Hawaii,Idaho,Illinois,Indiana,Iowa,Kansas,Kentucky,Louisiana,Maine,Maryland,"
    "Massachusetts,Michigan,Minnesota,Mississippi,Missouri,Montana,Nebraska,Nevada,New Hampshire,New Jersey,New Mexico,New York,North Carolina,North Dakota,Ohio,Oklahoma,Oregon,Pennsylvania,"
    "Rhode Island,South Carolina,South Dakota,Tennessee,Texas,Utah,Vermont,Virginia,Washington,West Virginia,Wisconsin,Wyoming").split(",")))
CODES = {v.lower(): k for k, v in STATES.items()}
STATE = "|".join([*sorted(map(re.escape, STATES.values()), key=len, reverse=True), *STATES])
PLACE = re.compile(rf"\bin (?:(?P<city>[A-Z][\w.'’-]*(?: [A-Z][\w.'’-]*)*),? )?(?P<state>{STATE})\b(?! [A-Z])")
CITY = re.compile(r"\bin (?P<city>[A-Z][\w.'’-]*(?: [A-Z][\w.'’-]*)*)")
LIMIT = re.compile(rf"\b[Oo]nly\b[^.?!]{{0,40}}?\b(?P<state>{STATE})\b")
BACK = re.compile(r"\b(he|she|they|his|her|hers|their|them|that (doctor|provider|one|person)|this (doctor|provider|one)|the (first|same) (one|doctor|provider))\b", re.I)
NEW = re.compile(r"\b(accept|accepts|accepting|taking|takes?) (any )?new patients\b", re.I)
LINE = re.compile(r"^NPI (?P<npi>\d{10}|not printed) \| (?P<name>[^|]*) \| (?P<specialty>[^|]*) \| (?P<address>.*), (?P<city>[^,|]*), (?P<state>[A-Z]{2}) (?P<zip>[\d-]*) \| "
                  r"phone (?P<phone>[^|]*) \| accepting new patients: (?P<accepting>[^|\n]*?)(?: \| [\d.]+ miles away)?(?: \| speaks: [^|\n]*?)?(?: \| (?P<path>\S.*) page (?P<page>\d+)(?: \| [^|\n]*)*)?$", re.M)


def code(state: str) -> str:
    return CODES.get(state.lower(), state.upper())


def lines(text: str) -> list[dict]:
    return [{k: ("" if v in ("not printed", None) else v) for k, v in m.groupdict().items()} for m in LINE.finditer(text)]


def total(text: str) -> int:
    m = re.search(r"returned: (\d+) providers in total", text)
    return int(m.group(1)) if m else 0


class StandIn:
    name = "stand-in"

    def __call__(self, messages: list[dict]) -> str:
        at = max(i for i, m in enumerate(messages) if m["role"] == "user" and not is_tool_result(m) and not m["content"].startswith((*OWN, "Tool error:")))
        ask, steps = messages[at]["content"], []
        for a, b in zip(messages[at + 1:], messages[at + 2:]):
            if a["role"] == "assistant" and is_tool_result(b) and (c := parse(a["content"]).call):
                steps.append((c["name"], c["args"], b["content"]))
        return self.next(ask, steps, messages[1:at])

    # ---- what was said before, as far as it is still in the conversation
    def limit(self, before: list[dict]) -> str:
        said = [x for m in before if m["role"] == "user" and not is_tool_result(m) and not m["content"].startswith(NOTES) for x in (m["content"].splitlines() if m["content"].startswith(KEPT) else [m["content"]])]
        found = [m for x in said if (m := LIMIT.search(x))]
        return code(found[-1]["state"]) if found else ""

    def last_npi(self, before: list[dict]) -> str:
        for m in reversed(before):
            if m["role"] == "assistant" and (c := parse(m["content"]).call) and c["name"] == "answer":
                got = [p["npi"] for p in c["args"].get("providers", []) if p.get("npi")]
                return got[0] if got else ""             # the last answer named nobody: better ask than pick someone from before
            if m["content"].startswith(KEPT) and (x := re.search(r"^- (\d{10}) ", m["content"], re.M)):
                return x.group(1)
        return ""

    # ---- one step
    def next(self, ask: str, steps: list, before: list[dict]) -> str:
        done = len(steps)
        if done and "\nNPI " in steps[-1][2] and not lines(steps[-1][2]):      # never call something missing because its line looks new
            return self.say("unclear", "I got a result, but I can't read it. Its form has changed.")
        limit = self.limit(before)
        numbers = re.findall(r"(?<!\d)[12]\d{9}(?!\d)", ask)
        phones = phones_in(ask)
        if LIMIT.search(ask) and "?" not in ask:
            return f"Understood. From now on I only look in {STATES[code(LIMIT.search(ask)['state'])]}."
        if re.search(r"\bNPI\b", ask) and numbers:
            return self.one(ask, numbers[0], steps)
        if phones:
            return self.listed(ask, {"phone": phones[0]}, f"with the phone number {phones[0][:3]}-{phones[0][3:6]}-{phones[0][6:]}", steps)
        place = self.place(ask, limit)
        body = PLACE.sub(" ", ask) if PLACE.search(ask) else CITY.sub(" ", ask)
        if limit and place.get("state", limit) != limit:
            return self.say("unclear", f"You asked me to look only in {STATES[limit]}, and this question is about {STATES[place['state']]}. Write \"only look in {STATES[place['state']]}\" to change that.")
        if name := self.person(ask, body):
            return self.named(ask, name, place, steps)
        kinds = self.kinds(body)
        if BACK.search(ask) and not place.get("city") and not translate(body)[1]:
            npi = steps[0][1].get("npi") if done and steps[0][0] == "get_provider" else self.last_npi(before)
            return self.one(ask, npi, steps) if npi else self.say("unclear", "I'm not sure who you mean. Please write the name or the NPI.")
        if kinds and place:
            return self.kind(ask, kinds, place, steps)
        if not done:
            return format_call("search_providers", {"text": ask[:300], "limit": 10})
        found = lines(steps[-1][2])
        if not found:
            return self.say("not_found", "I found nothing in the directories for this.")
        return self.say("unclear", "The stand-in model did not understand the question. These entries share the most words with it; they are not a complete answer.", found)

    def place(self, ask: str, limit: str) -> dict:
        m = PLACE.search(ask)
        out = {**({"city": m["city"]} if m["city"] else {}), "state": code(m["state"])} if m else {"city": c["city"]} if (c := CITY.search(ask)) else {}
        return out if out.get("state") or not limit else {**out, "state": limit}

    def person(self, ask: str, body: str) -> str:
        # Printed forms such as "Thiessen, Danielle R" come first, then "Dr. Danielle Thiessen".
        for p in (r"\b(?:number|address(?:es)?|NPI|offices?|specialty) (?:of|for) (?:Dr\.? )?(.+?)(?= in [A-Z]|\?|$)", r"\blooking for (?:Dr\.? )?([A-Z].+?)(?= in [A-Z]|[.?]|$)", r"^Is (?:Dr\.? )?(.+?) (?:in [A-Z].*)?accepting", r"^Who is (?:Dr\.? )?([A-Z].+?)(?= in [A-Z]|\?|$)",
                  r"\bDr\.? ([A-Z][\w'’-]+(?: [A-Z][\w'’-]+)*)"):
            if (m := re.search(p, ask)) and not BACK.fullmatch(m.group(1).strip()) and re.match(r"[A-Z]", m.group(1)):
                return m.group(1).strip(" .,")
        return ""

    def kinds(self, body: str) -> list[str]:
        rest, names = translate(body)
        if names:
            return names
        text = NEW.sub(" ", body)
        m = re.search(r"(?:which|what|how many|list|all|show me|find|any|different|every)\s+(?:the |all |different )*(.+?)\s+(?:providers?|doctors?|specialists?|clinics?|offices)\b", text, re.I)
        return [m.group(1).strip().lower()] if m else []

    # ---- kinds of question
    def one(self, ask: str, npi: str, steps: list) -> str:
        if not steps:
            return format_call("get_provider", {"npi": npi})
        text = steps[-1][2]
        found = lines(text)
        if not found:
            return self.say("not_found", f"NPI {npi} is in none of the directories.")
        name, first = found[0]["name"], found[0]
        offices = int(m.group(1)) if (m := re.search(r"(\d+) offices in total", text)) else len(found)
        if re.search(r"new patients", ask, re.I):
            return self.accepting(found)
        if re.search(r"\b(phone|number|call)\b", ask, re.I) and not re.search(r"\bwho\b", ask, re.I):
            return self.say("found", f"The phone number printed for {name} is {first['phone'] or 'missing'}.", found[:1])
        if re.search(r"\b(office|address|where)", ask, re.I):
            return self.say("found", f"{name} has {offices} {'office' if offices == 1 else 'offices'} in the directories" + (f". The first {len(found)} are listed." if offices > len(found) else "."), found, offices)
        return self.say("found", f"NPI {npi} is {name}, {first['specialty']}.", found[:1])

    def accepting(self, found: list[dict]) -> str:
        said = {p["accepting"] for p in found if p["accepting"]}
        name = found[0]["name"]
        if len(said) == 1 and all(p["accepting"] for p in found):
            return self.say("found", f"The directories print {'yes' if said == {'yes'} else 'no'} for {name}: {'accepting' if said == {'yes'} else 'not accepting'} new patients.", found)
        return self.say("unclear", f"The directories don't print whether {name} accepts new patients." if not said else f"The directories print different things for {name}'s offices, or nothing for some of them.", found)

    def named(self, ask: str, name: str, place: dict, steps: list) -> str:
        if not steps:
            return format_call("filter_providers", {"name": name, **place})
        found = lines(steps[0][2])
        if not found:
            if len(steps) == 1:
                return format_call("search_providers", {"text": " ".join([name, place.get("city", ""), place.get("state", "")]).strip(), "limit": 10})
            near = [p for p in lines(steps[1][2]) if self.alike(name, p["name"])]
            here = [p for p in near if all(plain(p[k]) == plain(v) for k, v in place.items())]
            if not here:
                where = f" in {', '.join(place.values())}" if place else ""
                return self.say("not_found", f"I found no {name}{where} in the directories." + (f" There are entries with this name elsewhere, for example in {near[0]['city']}, {near[0]['state']}." if near else ""))
            found = here[:1]
        people = {p["npi"] or p["name"]: p for p in found}
        if re.search(r"new patients", ask, re.I):
            return self.accepting(found)
        if len(people) > 1:
            return self.sourced(ask, steps, found, lambda f: self.say("found", f"{len(people)} different providers are listed under the name {name}.", f, len(people)))
        def text(f):
            p = f[0]
            if re.search(r"\baddress", ask, re.I):
                return f"{p['name']} is at {p['address']}, {p['city']}, {p['state']} {p['zip']}."
            return f"The phone number of {p['name']} in {p['city']}, {p['state']} is {p['phone'] or 'not printed'}." if re.search(r"phone|number|call", ask, re.I) else f"{p['name']}, {p['specialty']}, in {p['city']}, {p['state']}."
        return self.sourced(ask, steps, found[:1], lambda f: self.say("found", text(f), f))

    def sourced(self, ask: str, steps: list, found: list[dict], finish) -> str:
        """A filter gives no page, so the first provider is looked up once more to get one."""
        if found[0]["path"]:
            return finish(found)
        found = sorted(found, key=lambda p: not p["npi"]) if not found[0]["npi"] else found
        first = found[0]
        if first["npi"] and not any(s[0] == "get_provider" for s in steps):
            return format_call("get_provider", {"npi": first["npi"]})
        for p in (p for s in steps for p in lines(s[2]) if p["path"]):
            if p["npi"] == first["npi"] and p["address"] == first["address"] or p["npi"] == first["npi"] and first["npi"]:
                return finish([{**first, "path": p["path"], "page": p["page"]}, *found[1:]])
        return finish(found)

    def kind(self, ask: str, kinds: list[str], place: dict, steps: list) -> str:
        new = {"accepting": "yes"} if NEW.search(ask) else {}
        todo, got, counts = list(kinds), [], []
        filters = [s for s in steps if s[0] == "filter_providers"]
        for name, args, text in filters:
            if "No specialty is printed as" in text:
                other = re.search(r"hold these words: ([^,.]+)", text)
                if other and other.group(1) != "none" and len(filters) == 1:
                    todo.append(other.group(1))
                continue
            if "INCOMPLETE" in text and re.search(r"\ball\b", ask, re.I) and args.get("limit", 50) < 500:
                if not any(a["specialty"] == args["specialty"] and a.get("limit") == 500 for _, a, _ in filters):
                    return format_call("filter_providers", {**args, "limit": 500})
                continue
            got += lines(text)
            counts.append(total(text))
        asked = {a["specialty"] for _, a, _ in filters}
        if rest := [k for k in todo if k not in asked]:
            return format_call("filter_providers", {"specialty": rest[0], **place, **new})
        where = ", ".join(place[k] for k in ("city", "state") if k in place)
        what = " or ".join(k for k in todo if k in asked)
        if not got:
            return self.say("not_found", f"The directories list no {what} providers in {where}" + (" who accept new patients." if new else "."))
        people = {p["npi"] or p["name"] for p in got}
        exact = len(filters) == 1 or all("INCOMPLETE" not in t and "chars truncated" not in t for _, _, t in filters)
        n = counts[0] if len(counts) == 1 else len(people) if exact else None
        if n is None:                                    # the lists are too long to compare, and one provider can be on both
            each = " and ".join(f"{total(t)} {a['specialty']}" for _, a, t in filters if total(t))
            text = f"The directories list {each} providers in {where}. Someone listed under both counts in both."
        elif len(counts) == 1 and (m := re.search(r"NOT AN EXACT COUNT.*?By name there are (\d+)", next(t for _, _, t in filters if total(t)))):
            text = f"The directories have {n} {what} entries in {where}" + (" that accept new patients" if new else "") + f", under {m.group(1)} different names. Many have no printed NPI, so I can't give an exact number of people."
        else:
            text = f"The directories list {n} {what} {'provider' if n == 1 else 'providers'} in {where}" + (" who accept new patients." if new else ".")
        return self.sourced(ask, steps, got, lambda f: self.say("found", text, f, n))

    def alike(self, a: str, b: str) -> bool:
        words = plain(b).split()
        return all(any(SequenceMatcher(None, w, x).ratio() >= .75 for x in words) for w in plain(a).split() if len(w) > 1)

    def say(self, status: str, text: str, found: list[dict] | None = None, count: int | None = None) -> str:
        found = found or []
        providers = [{k: (digits(p[k].split(",")[0]) if k == "phone" else p[k]) for k in ("npi", "name", "phone", "address", "zip") if p[k]} for p in found]
        sources = [{"path": p["path"], "page": int(p["page"])} for p in found if p["path"]]
        unique = [dict(t) for t in dict.fromkeys(tuple(s.items()) for s in sources)]
        return format_call("answer", {"status": status, "text": text, "providers": providers, "sources": unique, **({"count": count} if count is not None else {})})

