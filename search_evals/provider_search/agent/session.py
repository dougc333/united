"""The agent's loop: one model call, at most one tool call, again, until it answers. Limits, not the model, end a bad run."""
from __future__ import annotations

import copy
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from provider_search.agent import protocol
from provider_search.agent.compaction import Compactor
from provider_search.agent.lm import LMCallable, OutputTruncated
from provider_search.agent.tokens import count_message_tokens, count_tokens
from provider_search.agent.tools import cached, provider_tools, run_tool


@dataclass
class Config:
    version: str = "C"                  # how to compact, see compaction.py
    context_budget: int = 12_000        # tokens; above this the conversation is compacted
    search: str = "better"              # or "everyday"
    distance: bool = True               # the filter knows miles between ZIP codes
    language: bool = True               # entries show languages, and the filter knows them
    sources: tuple = ()                 # columns of the directories that are joined, see pipelines/sources.py: hospitals, hours, ages
    max_turns: int = 20                 # model calls for one question
    token_budget: int = 400_000         # tokens for one question
    summarize: LMCallable | None = None    # writes summaries; the agent's own model if None
    take_notes: LMCallable | None = None   # version D: reads a finished turn and gives one fact per line
    cache: dict | None = None              # results of the provider tools, shared by sessions that repeat the same calls


@dataclass
class Result:
    status: str                         # done, max_turns, token_budget, malformed
    text: str
    answer: dict | None = None          # what the tool `answer` was given
    tokens: int = 0
    calls: list[dict] = field(default_factory=list)


class Session:
    def __init__(self, lm: LMCallable, con: sqlite3.Connection, config: Config):
        self.lm, self.con, self.config = lm, con, config
        self.compactor = Compactor(config.version, config.context_budget, config.summarize or lm)
        self.tools = self.make_tools()
        self.messages = [{"role": "system", "content": protocol.render(self.tools)}]
        self.transcript: list[dict] = []        # everything that happened, only ever added to
        self.on_event: Callable[[dict], None] | None = None      # called with each new entry of the transcript, see stream.py

    def fork(self, lm: LMCallable) -> Session:
        """A copy that goes on alone, so that one question can't help the next."""
        new = copy.copy(self)
        new.lm, new.messages, new.transcript = lm, copy.deepcopy(self.messages), copy.deepcopy(self.transcript)
        new.compactor, new.on_event = self.compactor.fork(), None
        new.tools = new.make_tools()
        return new

    def make_tools(self) -> list:
        tools = provider_tools(self.con, self.config.search, self.config.distance, self.config.language, self.config.sources)
        return (tools if self.config.cache is None else [cached(t, self.config.cache) for t in tools]) + self.compactor.tools()

    def log(self) -> str:
        """What the agent was really shown: the user's words and tool results, before any compaction. For the grader."""
        return "\n".join(e["content"] for e in self.transcript if e["type"] in ("user", "tool"))

    def context(self) -> str:
        """What the model sees now, without the instructions."""
        return "\n".join(m["content"] for m in self.messages[1:])

    def add(self, kind: str, content: str, **more) -> None:
        event = {"n": len(self.transcript), "time": round(time.time(), 3), "type": kind, "content": content, **more}
        self.transcript.append(event)
        if self.on_event:
            self.on_event(copy.deepcopy(event))

    def send(self, message: str) -> Result:
        start = len(self.transcript)
        self.add("user", message)
        self.messages.append({"role": "user", "content": message})
        result = self.loop(message)
        if self.config.version == "D" and self.config.take_notes and result.status == "done":
            turn = "\n".join(f"{e['type'].upper()}: {e['content']}" for e in self.transcript[start:] if e["type"] != "compaction")
            for fact in self.config.take_notes([{"role": "user", "content": turn}]).splitlines():
                self.compactor.remember(fact.lstrip("- "))
        return result

    def loop(self, message: str) -> Result:
        tokens, broken, calls = 0, 0, []
        for _ in range(self.config.max_turns):
            if tokens >= self.config.token_budget:
                return Result("token_budget", "Stopped: token limit.", tokens=tokens, calls=calls)
            before = self.compactor.count
            self.messages = self.compactor(self.messages, message)
            if self.compactor.count > before:
                self.add("compaction", self.context())
            tokens += count_message_tokens(self.messages)
            try:
                reply = self.lm(self.messages)
                parsed = protocol.parse(reply)
            except OutputTruncated as e:
                reply, parsed = e.text, protocol.Reply(e.text, error="Your reply was cut off. Write a shorter one.")
            tokens += count_tokens(reply)
            self.add("assistant", parsed.text, raw=reply, call=parsed.call, tokens=tokens, context_tokens=count_message_tokens(self.messages))
            self.messages.append({"role": "assistant", "content": reply})
            if parsed.error:
                broken += 1
                self.add("error", parsed.error)
                if broken >= 3:
                    return Result("malformed", "Stopped: three broken replies in a row.", tokens=tokens, calls=calls)
                self.messages.append({"role": "user", "content": f"Tool error: {parsed.error}"})
                continue
            broken = 0
            if parsed.call is None:
                return Result("done", parsed.text, tokens=tokens, calls=calls)
            name, args = parsed.call["name"], parsed.call["args"]
            status, content = run_tool(self.tools, name, args)
            calls.append({"name": name, "args": args, "status": status})
            if name == "answer" and status == "ok":
                self.add("answer", args["text"], answer=args)
                return Result("done", args["text"], args, tokens, calls)
            shown = self.compactor.clip(content)            # the log holds what the agent was shown, not what was cut away
            self.add("tool", shown, name=name, status=status, full_length=len(content))
            self.messages.append({"role": "user", "content": f"Tool {name} returned: {shown}"})
        return Result("max_turns", "Stopped: too many steps.", tokens=tokens, calls=calls)
