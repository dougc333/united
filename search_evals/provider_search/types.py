"""Data that crosses adapters.py. The agent types (ToolSpec, ToolResult, AgentConfig) come with the agent, step 3 of design.md."""
from __future__ import annotations

from typing import Literal, TypedDict

# value: any one right value is enough    set: every provider or office is needed    count: a number
# any: one provider from the list         none: the directories don't have it
Mode = Literal["value", "set", "count", "any", "none"]
Outcome = Literal["right", "no_page", "incomplete", "honest_miss", "wrong", "invented"]


class Question(TypedDict):
    id: str
    set: Literal["practice", "test"]
    type: str
    text: str
    mode: Mode
    ask: str            # npi, name, phone, address, provider, count, accepting
    where: dict         # what the answer key is worked out from, so that it can be worked out again on new data
    key: dict           # providers: {id: {npi, names, phones, offices, pages}}, count


class Answer(TypedDict, total=False):
    status: Literal["found", "not_found", "unclear"]
    providers: list[dict]       # each may have npi, name, phone, address, zip
    count: int
    sources: list[dict]         # path, page
    text: str                   # what the user reads


class Grade(TypedDict):
    outcome: Outcome
    why: str
