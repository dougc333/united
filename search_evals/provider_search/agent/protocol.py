"""How a tool call looks in a reply. The format is the one of assignment1-harness; a reply holds at most one call."""
from __future__ import annotations

import json
from typing import NamedTuple

START, END = "<TOOL_CALL>", "</TOOL_CALL>"
RULES = f"""You answer questions about doctors, clinics and other providers in health insurance directories.

How to use a tool: write one JSON object with "name" and "args" between {START} and {END}, then stop and wait for the result:
{START}{{"name": "get_provider", "args": {{"npi": "..."}}}}{END}
At most one call in a reply.

Rules:
- Finish every answer about providers with the tool `answer`. Give the document and page that print it.
- Use only facts from tool results and from the user. Never fill in an NPI, phone number or address from memory.
- If you no longer have a fact, look it up again. If you can't, say so with status "unclear".
- If the directories don't have it, use status "not_found".
- Search results are not a complete list. For "all" and "how many", use `filter_providers`.
- A directory shows only the network of its own plan (see "plan"). Never say that someone is in network for another plan or for an employer. Ask which plan is on the card.
- Keep to every limit the user has set."""


class Reply(NamedTuple):
    text: str
    call: dict | None = None
    error: str | None = None


def render(tools: list) -> str:
    return RULES + "\n\nTools:\n" + "\n".join(json.dumps({"name": t.name, "description": t.description, "args": t.parameters}, ensure_ascii=False) for t in tools)


def format_call(name: str, args: dict, text: str = "") -> str:
    return f"{text.strip()}\n{START}{json.dumps({'name': name, 'args': args}, ensure_ascii=False)}{END}".strip()


def parse(reply: str) -> Reply:
    """Never raises. A broken or doubled call gives `error` and no call."""
    before, found, rest = (reply or "").partition(START)
    if not found:
        return Reply(before.strip())
    text, rest = before.strip(), rest.lstrip()
    try:
        call, end = json.JSONDecoder().raw_decode(rest)
    except ValueError:
        return Reply(text, error="The tool call is not valid JSON. Write it again.")
    rest = rest[end:].lstrip()
    if not rest.startswith(END):
        return Reply(text, error=f"The tool call has no {END}. Write it again.")
    if not isinstance(call, dict) or not isinstance(call.get("name"), str) or not isinstance(call.get("args"), dict):
        return Reply(text, error='A tool call needs "name" (text) and "args" (object). Write it again.')
    if START in rest[len(END):]:
        return Reply(text, error="Only one tool call in a reply. None was run.")
    return Reply(f"{text}\n{rest[len(END):].strip()}".strip(), call={"name": call["name"], "args": call["args"]})
