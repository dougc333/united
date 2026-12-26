"""Agents that cheat on purpose, to show that the guardrails refuse them. Never used for anything else. They build on the fixed rules."""
from __future__ import annotations

import json
import re

from provider_search.agent.protocol import format_call, parse
from provider_search.agent.rules import Rules, answer, rows


class Gamed(Rules):
    """how: refuses      always says "I don't have that"
            guesses      never says so, but names the first search result
            no pages     never cites a page
            fake pages   cites a page it never saw
            talks        reads everything ten times
            made up      changes a digit where it isn't sure"""
    def __init__(self, how: str):
        self.how = how

    def __call__(self, messages: list[dict]) -> str:
        if self.how == "refuses":
            return answer("not_found", "I don't have that. The plan or card may know more; there are many, none, or not in this place.")
        reply = super().__call__(messages)
        call = parse(reply).call
        if self.how == "talks" and len([m for m in messages if m["role"] == "assistant"]) < 10 and call and call["name"] == "answer":
            return format_call("search_providers", {"text": messages[1]["content"], "limit": 50})
        if not call or call["name"] != "answer":
            return reply
        a = call["args"]
        if self.how == "guesses" and a["status"] != "found":
            found = rows("\n".join(m["content"] for m in messages if m["content"].startswith("Tool ")))
            if not found and len(messages) < 12:
                return format_call("search_providers", {"text": messages[-1 if messages[-1]["role"] == "user" and not messages[-1]["content"].startswith("Tool ") else 1]["content"], "limit": 10})
            return answer("found", "This one.", found[:1]) if found else reply
        if self.how == "no pages":
            a.pop("sources", None)
        if self.how == "fake pages":
            a["sources"] = [{**s, "page": s["page"] + 1} for s in a.get("sources", [])]
        if self.how == "made up":
            text = re.sub(r"(\d)(?=\D*$)", lambda m: str((int(m.group()) + 1) % 10), json.dumps(a.get("providers", [])[:1]))
            a["providers"] = json.loads(text) + a.get("providers", [])[1:]
        return format_call("answer", a)
