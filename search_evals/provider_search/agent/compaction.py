"""Six ways to shorten a conversation that no longer fits. Everything else in the agent is the same, so differences come from here.

A  nothing is shortened            B  assignment1-harness as it is      C  B without the cuts, summary in pieces
D  C + notes saved during the work   E  C + the old messages stay searchable   F  no summary: the user's own words, and the NPIs seen
"""
from __future__ import annotations

import copy
import re
import sqlite3

from provider_search.agent import harness_compaction, split_compaction
from provider_search.agent.lm import LMCallable
from provider_search.agent.tokens import count_message_tokens, count_tokens
from provider_search.agent.tools import TEXT, Tool, schema
from provider_search.data import plain

VERSIONS = "ABCDEF"
SUMMARY = harness_compaction.SUMMARY_PREFIX
NOTES, HISTORY, KEPT = "[Saved notes]", "[Older messages]", "[Kept from earlier turns, without a summary]"
OWN = (SUMMARY, NOTES, HISTORY, KEPT)                       # messages written by compaction, not by the user or a tool
CUT = " ...[cut to fit]... "


def is_tool_result(m: dict) -> bool:
    return m["role"] == "user" and m["content"].startswith("Tool ")


class Compactor:
    """Holds what must survive outside the conversation: `archive`, every message taken out so far, and `notes`."""
    def __init__(self, version: str, budget: int, summarize: LMCallable):
        if version not in VERSIONS:
            raise ValueError(f"unknown version {version!r}")
        self.version, self.budget, self.summarize = version, budget, summarize
        self.archive: list[dict] = []
        self.notes: list[str] = []
        self.count = 0                                      # how often older turns were replaced by a summary (F: by its list)
        self.emptied = 0                                    # B only: how often older tool results were emptied without a summary

    def fork(self) -> Compactor:
        new = copy.copy(self)
        new.archive, new.notes = copy.deepcopy(self.archive), list(self.notes)
        return new

    def clip(self, content: str) -> str:
        return content if self.version == "A" else harness_compaction.clip_tool_result(content, self.budget)

    def __call__(self, messages: list[dict], current: str) -> list[dict]:
        if self.version == "A" or count_message_tokens(messages) <= self.budget:
            return messages
        if self.version == "B":
            new = harness_compaction.compact_messages(messages, self.budget, self.summarize, current)
        elif self.version == "F":
            new = self.keep_words(messages, current)
        else:
            extra = self.extra()
            plain_messages = [m for m in messages if not m["content"].startswith((NOTES, HISTORY))]
            new = split_compaction.compact_messages(plain_messages, self.budget - count_message_tokens(extra), self.summarize, current)
            at = 2 if len(new) > 1 and new[1]["content"].startswith(SUMMARY) else 1
            new = new[:at] + extra + new[at:]
        stay = {m["content"] for m in new}
        gone = [m for m in messages[1:] if m["content"] not in stay and not m["content"].startswith(OWN)]
        if self.version == "B":
            summarized = any(m["content"].startswith(SUMMARY) and m not in messages for m in new)
            self.count += summarized
            self.emptied += not summarized and new != messages
        else:
            self.count += bool(gone)
        self.archive += [m for m in gone if self.version != "F"]            # F has filed them already
        return new

    def extra(self) -> list[dict]:
        if self.version == "D" and self.notes:
            room, lines = self.budget // 8 * 4, []
            for n in reversed(self.notes):                                  # newest first, until the space is used
                if sum(map(len, lines)) + len(n) > room:
                    break
                lines.insert(0, f"- {n}")
            left_out = len(self.notes) - len(lines)
            return [{"role": "user", "content": "\n".join([f"{NOTES} Later lines win over earlier ones." + (f" {left_out} older notes are not shown; use recall." if left_out else ""), *lines])}]
        if self.version == "E":
            return [{"role": "user", "content": f"{HISTORY} Every earlier message is saved word for word. If a detail is missing or doubtful, look it up with search_history before you answer."}]
        return []

    def keep_words(self, messages: list[dict], current: str) -> list[dict]:
        """F: the user's messages word for word, then one line for each provider that tools have shown."""
        at = max((i for i, m in enumerate(messages) if m["role"] == "user" and m["content"] == current), default=len(messages) - 1)
        self.archive += [m for m in messages[1:at] if not m["content"].startswith(OWN)]
        tail = messages[at + 1:]
        while tail and count_message_tokens([messages[0], messages[at], *tail]) > self.budget // 2:
            self.archive.append(tail.pop(0))                                # results of the current question leave too, but their NPIs stay
        words = [m["content"] for m in self.archive if m["role"] == "user" and not is_tool_result(m)]
        most = self.budget // 4 * 4
        while sum(map(len, words)) > most and max(map(len, words)) > 200:   # shorten only the longest, and say so
            i = max(range(len(words)), key=lambda i: len(words[i]))
            keep = max(90, (len(words[i]) - (sum(map(len, words)) - most)) // 2 - len(CUT))
            words[i] = words[i].replace(CUT, " ")[:keep] + CUT + words[i][-keep:]
        left_out = 0
        while sum(map(len, words)) > most and len(words) > 4:               # hundreds of short messages: the first ones often set the limits, the last ones are current
            words.pop(len(words) // 3)
            left_out += 1
        seen = {}
        for m in self.archive:
            if is_tool_result(m):
                shown = re.findall(r"NPI (\d{10}) \| ([^|\n]+)", m["content"])
                for npi, name in shown:
                    short = len({n for n, _ in shown}) <= 10 or npi in seen and seen[npi][0]
                    seen.pop(npi, None)
                    seen[npi] = (short, name.strip())
        lines, room = [], self.budget // 5 * 4
        order = sorted(reversed(seen.items()), key=lambda s: not s[1][0])   # looked up one by one before members of long lists, then newest first
        for npi, (_, name) in order:
            if room < 0:
                break
            lines.append(f"- {npi} {name}")
            room -= len(lines[-1]) + 1
        text = "\n".join([KEPT, "What the user wrote, oldest first, word for word. Later messages win over earlier ones:", *(f"- {w}" for w in words), *([f"({left_out} messages from the middle are left out.)"] if left_out else []),
                          f"Providers that tools have shown, the ones from long lists last ({len(lines)} of {len(seen)}). Only NPI and name are kept: get everything else again with get_provider.", *lines])
        return [messages[0], {"role": "user", "content": text}, messages[at], *tail]

    def tools(self) -> list[Tool]:
        if self.version == "D":
            return [Tool("remember", "Saves one short fact outside the conversation, for example a limit the user set, a correction, a decision, or an NPI with its phone number.", schema(["fact"], fact=TEXT), self.remember),
                    Tool("recall", "Finds saved notes by their words.", schema(["text"], text=TEXT), lambda text: "\n".join(find(self.notes, text)) or "No note has these words.")]
        if self.version == "E":
            return [Tool("search_history", "Finds lines in the older messages of this conversation by their words.", schema(["text"], text=TEXT), self.search_history)]
        return []

    def remember(self, fact: str) -> str:
        if fact.strip() and fact.strip() not in self.notes:
            self.notes.append(fact.strip())
        return "Saved."

    def search_history(self, text: str) -> str:
        lines = [f"{'tool' if is_tool_result(m) else m['role']}: {x}" for m in self.archive for x in m["content"].splitlines() if x.strip()]
        return "\n".join(find(lines, text)) or "No older message has these words."


def find(lines: list[str], text: str, k: int = 8) -> list[str]:
    """BM25 over lines; the k best, in the order in which they were said."""
    words = list(dict.fromkeys(plain(text).split()))
    if not words or not lines:
        return []
    db = sqlite3.connect(":memory:")
    db.execute("create virtual table t using fts5(line)")
    db.executemany("insert into t(rowid, line) values(?,?)", [(i, plain(x)) for i, x in enumerate(lines)])
    hits = db.execute("select rowid from t where t match ? order by bm25(t), rowid desc limit ?", (" OR ".join(f'"{w}"' for w in words), k)).fetchall()
    db.close()
    return [lines[i] for i, in sorted(hits)]


__all__ = ["Compactor", "VERSIONS", "find", "count_tokens"]
