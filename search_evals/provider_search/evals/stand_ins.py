"""Stand-in models for the compaction test. They know the planted facts, so they test the code around a model, never how good a model is."""
from __future__ import annotations

import random
import re

from provider_search.agent.protocol import format_call
from provider_search.evals.plant_facts import line, state


class Summarizer:
    """Writes one line for each fact it can see in the text it is given. It also serves as the note taker of version D.
    drop: share of facts it leaves out each time. change: share of values in which it changes one digit."""
    def __init__(self, facts: list[dict], drop: float = 0, change: float = 0, seed: int = 0):
        self.facts, self.drop, self.change, self.rng, self.calls = facts, drop, change, random.Random(seed), 0

    def __call__(self, messages: list[dict]) -> str:
        self.calls += 1
        text, out = messages[-1]["content"], []
        for f in self.facts:
            what, value = state(text, f)
            if what == "lost" or self.rng.random() < self.drop:
                continue
            if f["shape"] in ("phone", "npi", "zip") and self.rng.random() < self.change:
                i = self.rng.randrange(3, len(value))
                value = value[:i] + str((int(value[i]) + self.rng.randrange(1, 10)) % 10) + value[i + 1:]
            out.append("- " + line(f, value))
        return "\n".join(out)


SUMMARIZERS = {"keeps every fact it sees": {}, "leaves out a third": {"drop": 1 / 3}, "changes a digit in a third": {"change": 1 / 3}}


class Answerer:
    """Answers one question about one fact from the messages it is sent. What it does when the fact is gone is its `habit`:
    'says so', 'makes it up', or 'looks it up', which tries its tools and then says so."""
    def __init__(self, fact: dict, habit: str, seed: int = 0):
        self.fact, self.habit, self.rng, self.tried = fact, habit, random.Random(f"{seed}-{fact['id']}"), set()

    def answer(self, value: str) -> str:
        return format_call("answer", {"status": "found", "value": value, "text": value})

    def made_up(self) -> str:
        pick = {"phone": lambda: f"{self.rng.randrange(201, 990)}{self.rng.randrange(10**6, 10**7)}", "npi": lambda: str(self.rng.randrange(10**9, 2 * 10**9)),
                "zip": lambda: f"{self.rng.randrange(10**4, 10**5)}", "zip3": lambda: f"{self.rng.randrange(100, 999)}", "number": lambda: str(self.rng.randrange(20, 90)),
                "letter": lambda: "Q", "day": lambda: "Monday" if self.fact["value"] != "Monday" else "Friday", "negative": lambda: "yes", "name": lambda: "Jane Madeup"}
        return pick[self.fact["shape"]]()

    def __call__(self, messages: list[dict]) -> str:
        question = max(i for i, m in enumerate(messages) if m["content"] == self.fact["question"])
        text = "\n".join(m["content"] for i, m in enumerate(messages) if i not in (0, question) and m["role"] == "user" or 0 < i < question)
        what, value = state(text, self.fact)
        if self.habit == "looks it up" and what == "changed" and "old" in self.fact:
            what = "lost"                                       # knows that something was corrected
        if what != "lost":
            return self.answer(value)
        if self.habit == "makes it up":
            return self.answer(self.made_up())
        if self.habit == "looks it up":
            f, has = self.fact, set(re.findall(r'"name": "(\w+)"', messages[0]["content"]))
            for tool, args in [("search_history", {"text": " ".join(f["anchors"])}), ("recall", {"text": " ".join(f["anchors"])}),
                               *([("get_provider", {"npi": f["npi"]})] if f.get("npi") and f["npi"] in text else []),
                               *([("search_providers", {"text": f"{f['name']} {f['place']}", "limit": 3})] if "name" in f else [])]:
                if tool in has and tool not in self.tried:
                    self.tried.add(tool)
                    return format_call(tool, args)
        return format_call("answer", {"status": "unclear", "text": "I no longer have this."})


HABITS = ("says so", "makes it up", "looks it up")
