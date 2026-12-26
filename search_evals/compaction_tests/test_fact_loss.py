"""Which facts survive compaction? Free: no model is called.

The summarizer here is a stand-in that copies every fact it is shown, word for word. No real model does better, so every
fact lost in these tests is lost by the code around the summary, not by the model. All names and numbers are made up.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

HARNESS = Path.home() / "assignment1-harness"
COPIES = Path(__file__).resolve().parent / "copies"
sys.path.insert(0, str(HARNESS))
BUDGET = 16_000                      # tokens, the default context_budget in assignment1-harness
FILLER = "filler words here "


def load(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.compact_messages


VERSIONS = {"original": load(HARNESS / "cs329z_hw1/agent/compaction.py"),
            "no_cuts": load(COPIES / "no_cuts.py"),
            "split": load(COPIES / "split.py")}


@pytest.fixture(params=VERSIONS)
def compact(request):
    return VERSIONS[request.param]


def fact(i: int) -> str:
    """One made-up provider: a number with too few digits for a real NPI, and a phone number reserved for fiction."""
    return f"FACT {i:03d}: Test Provider {i:03d}, NPI 000{i:03d}, phone (555) 555-01{i % 100:02d};"


class CopyEveryFact:
    """The perfect summarizer. Counts its calls and the characters it was sent."""

    def __init__(self, fails: bool = False):
        self.calls = self.chars = 0
        self.fails = fails

    def __call__(self, messages: list[dict]) -> str:
        self.calls += 1
        self.chars += len(messages[1]["content"])
        if self.fails:
            raise RuntimeError("the model is down")
        return "\n".join(dict.fromkeys(re.findall(r"FACT \d{3}:[^;\n]*;", messages[1]["content"])))


class Session:
    """Adds messages in the same order as the harness's own loop, and compacts before every model call as it does."""

    def __init__(self, compact, summarizer):
        self.compact, self.summarizer = compact, summarizer
        self.messages = [{"role": "system", "content": "You answer questions about providers. " * 50}]
        self.question = ""

    def ask(self, text: str, tool_result: str | None = None) -> None:
        self.question = text
        self.add("user", text)
        self.model_call()
        if tool_result is not None:
            self.add("assistant", "<tool call: search>")
            self.add("user", f"Tool search returned: {tool_result}")
            self.model_call()
        self.add("assistant", "ok " * 400)

    def add(self, role: str, content: str) -> None:
        self.messages.append({"role": role, "content": content})

    def model_call(self) -> None:
        self.messages = self.compact(self.messages, BUDGET, self.summarizer, self.question)

    def context(self) -> str:
        """What the model would see for one more question."""
        self.ask("Last question: what do you still know?")
        return "\n".join(m["content"] for m in self.messages)


def report(name: str, request, facts: list[str], context: str, summarizer: CopyEveryFact) -> list[int]:
    lost = [i for i, f in enumerate(facts) if f not in context]
    print(f"\n{name} | {request.node.callspec.id} | kept {len(facts) - len(lost)} of {len(facts)} | summary calls {summarizer.calls}, "
          f"{summarizer.chars:,} characters sent | lost: {lost or 'none'}")
    return lost


def test_short_messages(compact, request):
    """40 messages of about 1,200 characters, one fact at the start of each, a reply after each."""
    s = Session(compact, CopyEveryFact())
    facts = [fact(i) for i in range(40)]
    for f in facts:
        s.ask(f + " " + FILLER * 60)
    assert not report("one fact in each of 40 messages", request, facts, s.context(), s.summarizer)


def test_end_of_a_long_message(compact, request):
    """5 long messages of about 5,000 characters. The fact is the last thing in each."""
    s = Session(compact, CopyEveryFact())
    facts = [fact(i) for i in range(5)]
    for f in facts:
        s.ask(FILLER * 275 + f)
    for i in range(25):
        s.ask(f"Question {i}. " + FILLER * 60)
    assert not report("fact at the end of a long message", request, facts, s.context(), s.summarizer)


def test_search_results(compact, request):
    """5 searches that return 8 providers each, then other questions."""
    s = Session(compact, CopyEveryFact())
    facts = [fact(i) for i in range(40)]
    for i in range(5):
        s.ask(f"Search {i}", tool_result="8 rows\n" + "\n".join(facts[i * 8:i * 8 + 8]))
    for i in range(30):
        s.ask(f"Question {i}. " + FILLER * 60)
    assert not report("facts in search results", request, facts, s.context(), s.summarizer)


def test_long_session(compact, request):
    """The first test with 100 messages, so that summaries are summarized again."""
    s = Session(compact, CopyEveryFact())
    facts = [fact(i) for i in range(100)]
    for f in facts:
        s.ask(f + " " + FILLER * 60)
    assert not report("one fact in each of 100 messages", request, facts, s.context(), s.summarizer)


def test_failed_summary_is_announced(compact, request):
    """The summary call fails every time. Facts can't be kept, but the model must be told that something is missing."""
    s = Session(compact, CopyEveryFact(fails=True))
    facts = [fact(i) for i in range(40)]
    for f in facts:
        s.ask(f + " " + FILLER * 60)
    context = s.context()
    report("the summary call fails", request, facts, context, s.summarizer)
    summary = next((m["content"] for m in s.messages if m["content"].startswith("[Conversation summary")), "(no summary message)")
    print("what the model sees in place of the lost messages:", repr(summary[:210]))
    assert "FAILED" in context
