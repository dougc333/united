"""Stand-in models. There is no class that calls a real model: that comes with the pilot, after a yes."""
from __future__ import annotations

import copy
from typing import Any, Callable, Sequence

LMCallable = Callable[[list[dict]], str]


class OutputTruncated(Exception):
    """A reply that hit the output limit; `text` is what came before."""
    def __init__(self, text: str = ""):
        super().__init__("the reply was cut off")
        self.text = text


class ScriptExhausted(Exception):
    pass


class ScriptedLM:
    """Replays fixed replies. An entry is a string, a function of the messages, or {"text", "tool_call": {"name", "args"}}.
    After the idea in assignment1-harness, cs329z_hw1/llm.py. `calls` holds what was sent."""
    def __init__(self, script: Sequence[Any], repeat_last: bool = False):
        self.script, self.repeat_last, self.calls = list(script), repeat_last, []

    def __call__(self, messages: list[dict]) -> str:
        from provider_search.agent.protocol import format_call
        i = len(self.calls)
        self.calls.append(copy.deepcopy(messages))
        if i >= len(self.script):
            if not (self.repeat_last and self.script):
                raise ScriptExhausted(f"call {i + 1}, but the script has {len(self.script)} replies")
            i = -1
        entry = self.script[i]
        if callable(entry):
            return entry(self.calls[-1])
        if isinstance(entry, dict):
            return format_call(entry["tool_call"]["name"], entry["tool_call"]["args"], entry.get("text", ""))
        return entry
