# Compaction: what gets lost, and why

25 December 2026. Compares `~/assignment1-harness` (your harness) with LangChain's deepagents 0.7.56.

## Short answer

- **deepagents looks better at compaction, not at memory for facts.** It saves the full old conversation to a file and tells the agent where it is. Your harness has the better memory: single facts, searched with BM25.
- **Your harness loses facts before the summary is written.** Code cuts the text first, so even a perfect summarizer can't keep them.
- **Worst case for provider search: 0 of 40 facts from search results survive.** Old tool results are shortened to at most 80 characters before the summary.
- **A changed copy kept every fact in the same tests**, for about 2.5 times as much text sent to the summarizer. Your harness itself is unchanged.
- **Added later the same day:** in longer sessions that copy also summarizes far more often, so it loses more than your harness when the summarizer drops facts. See `design.md`, section 11.

**What was run:** your harness's compaction code, with a stand-in for the model. **Only read, not run:** deepagents. **Not measured:** how much a real model forgets when it writes the summary. That comes on top of the losses here.

## 1. Results

The stand-in summarizer copies every fact it is shown, word for word. No real model does better, so each loss below comes from the code around the summary.

Facts kept:

| Test | Your harness | Cuts removed | Cuts removed, split into several summaries |
|---|---|---|---|
| One fact in each of 40 messages | **25 of 40** | 36 of 40 | 40 of 40 |
| Fact at the end of a 5,000-character message | **0 of 5** | 5 of 5 | 5 of 5 |
| Facts in search results | **0 of 40** | 0 of 40 | 40 of 40 |
| One fact in each of 100 messages | **44 of 100** | 44 of 100 | 100 of 100 |
| The summary call fails | **14 of 40, no warning** | 14 of 40, no warning | 14 of 40, and the model is told |

What it costs, for the 40 messages:

| | Your harness | Cuts removed | Split |
|---|---|---|---|
| Summary calls | 1 | 1 | 3 |
| Characters sent to the summarizer | 24,024 | 61,359 | 61,359 |
| Largest summary allowed | 350 tokens | 350 tokens | 4,000 tokens |

A larger summary also takes more room in every later call: up to a quarter of the 16,000-token context.

## 2. Where the text is cut

All in `cs329z_hw1/agent/compaction.py`. There are four places, and each one loses facts by itself.

**Cut 1: each message to 1,200 characters** (lines 30 and 31). Anything later in a long message is gone.

```python
        if len(text) > 1200:
            text = text[:1200] + " ...[truncated]"
```

**Cut 2: the middle of the conversation** (lines 35 and 36). Only the first and last 12,000 characters reach the summarizer.

```python
    if len(transcript_blob) > 24_000:
        transcript_blob = transcript_blob[:12_000] + "\n...[middle omitted]...\n" + transcript_blob[-12_000:]
```

**Cut 3: the summary itself** (line 96 sets the limit, lines 50 to 52 cut). At most 350 tokens, which is 1,400 characters or about 22 of the test facts. This is why removing cuts 1 and 2 alone isn't enough.

```python
        summary_cap = min(350, max(100, context_budget // 8))
```

**Cut 4: old tool results** (from line 79). They are replaced by their first line, at most 80 characters, before the summary is written. If that frees enough room, no summary is made at all.

```python
            first_line = content.splitlines()[0][:80]
            msgs[i]["content"] = f"{first_line} ... [earlier tool output compacted]"
```

**When the summary call fails** (lines 45 to 48), the error is swallowed. The model sees only "Earlier turns summarized." and has no sign that anything is missing.

```python
    except Exception:
        summary = ""

    summary = (summary or "").strip() or "Earlier turns summarized."
```

The full log of the session is still kept in memory, but the agent has no tool to look something up in it.

## 3. The test where 15 of 40 facts were lost

40 messages of about 1,200 characters. Each starts with one made-up provider, and each gets a reply of about 1,200 characters.

1. After 26 messages the conversation passes 16,000 tokens, and compaction starts.
2. The old text is 61,359 characters. Cut 2 keeps the first 12,000 and the last 12,000.
3. The first part holds facts 0 to 5. The last part holds facts 21 to 25.
4. **Facts 6 to 20 are in the dropped middle: 15 facts.** The summarizer never sees them.
5. Facts 26 to 39 came after the compaction and are still there in full.

Cut 1 does no harm here, because each fact is at the start of its message. The second test shows cut 1: with the fact at the end of a long message, all 5 are lost.

In the 100-message test the summary is itself summarized again, and 56 facts are lost.

## 4. How the changed copy differs

- No cut of single messages or of the middle.
- Text over 24,000 characters is summarized in pieces, one call each. Pieces end at a line break.
- Tool results go into the summary before they are removed.
- The summary may take a quarter of the context instead of 350 tokens.
- If a call fails, the summary says which part is missing and tells the model not to guess.

With this copy in place of the original, your harness's own 6 free compaction tests still pass, including the one that checks the size limit on every call.

**It is a test version, not a finished fix.** With a real model, a longer summary can still drop or change a number. After enough messages, any size limit is reached. The safer design is to also save the old messages where the agent can search them, as deepagents does.

## 5. Compared with deepagents

| | Your harness | deepagents 0.7.56 (read only) |
|---|---|---|
| When it compacts | When the next call would pass the context budget (16,000 tokens by default) | At 85% of the model's limit, or at 170,000 tokens if the limit is unknown |
| Kept word for word | The current question and what follows it | The last 10%, or 6 messages if the limit is unknown |
| Old messages | In the log, out of the agent's reach | Saved to `/conversation_history/<session>.md`; the summary names the file |
| Large tool results | Middle cut out when they arrive; older ones shortened to 80 characters | Over about 20,000 tokens: saved to a file the agent can search |
| Instruction to copy numbers and IDs exactly | Yes | Not in the prompt |
| Check of the summary against the original | None | None that I found |
| Memory | `remember` saves single facts, `recall` finds them with BM25; the last 30 are loaded when a session starts | AGENTS.md files, always loaded whole; the agent edits them itself |

For provider search I would combine them: your searchable facts and copying rule, plus a saved history that the agent can search.

deepagents sources: [summarization.py](https://github.com/langchain-ai/deepagents/blob/main/libs/deepagents/deepagents/middleware/summarization.py), [filesystem.py](https://github.com/langchain-ai/deepagents/blob/main/libs/deepagents/deepagents/middleware/filesystem.py), [memory.py](https://github.com/langchain-ai/deepagents/blob/main/libs/deepagents/deepagents/middleware/memory.py)

## 6. Run it

Free, and it takes under a second. It writes nothing into assignment1-harness.

```bash
~/united/search_evals/compaction_tests/run.sh
```

A failed test means that facts were lost, so 9 failures are expected: 5 for your harness and 4 for the copy with only the cuts removed. The split copy passes all 5.

The real output, without pytest's own lines:

```
one fact in each of 40 messages | original | kept 25 of 40 | summary calls 1, 24,024 characters sent | lost: [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]
one fact in each of 40 messages | no_cuts | kept 36 of 40 | summary calls 1, 61,359 characters sent | lost: [22, 23, 24, 25]
one fact in each of 40 messages | split | kept 40 of 40 | summary calls 3, 61,359 characters sent | lost: none
fact at the end of a long message | original | kept 0 of 5 | summary calls 1, 24,024 characters sent | lost: [0, 1, 2, 3, 4]
fact at the end of a long message | no_cuts | kept 5 of 5 | summary calls 1, 61,169 characters sent | lost: none
fact at the end of a long message | split | kept 5 of 5 | summary calls 3, 61,169 characters sent | lost: none
facts in search results | original | kept 0 of 40 | summary calls 1, 24,024 characters sent | lost: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39]
facts in search results | no_cuts | kept 0 of 40 | summary calls 1, 62,069 characters sent | lost: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39]
facts in search results | split | kept 40 of 40 | summary calls 3, 62,099 characters sent | lost: none
one fact in each of 100 messages | original | kept 44 of 100 | summary calls 3, 72,072 characters sent | lost: [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 49, 50, 51, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77]
one fact in each of 100 messages | no_cuts | kept 44 of 100 | summary calls 3, 186,977 characters sent | lost: [22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77]
one fact in each of 100 messages | split | kept 100 of 100 | summary calls 9, 184,300 characters sent | lost: none
the summary call fails | original | kept 14 of 40 | summary calls 1, 24,024 characters sent | lost: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25]
what the model sees in place of the lost messages: '[Conversation summary of earlier turns]\nEarlier turns summarized.'
the summary call fails | no_cuts | kept 14 of 40 | summary calls 1, 61,359 characters sent | lost: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25]
what the model sees in place of the lost messages: '[Conversation summary of earlier turns]\nEarlier turns summarized.'
the summary call fails | split | kept 14 of 40 | summary calls 3, 61,359 characters sent | lost: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25]
what the model sees in place of the lost messages: "[Conversation summary of earlier turns]\n[SUMMARY FAILED for part 1 of 3: what was said there is missing. Say so, don't guess.]\n[SUMMARY FAILED for part 2 of 3: what was said there is missing. Say so, don't gues"

9 failed, 6 passed
```

## 7. The test code

All names and numbers are made up. The NPIs have too few digits to be real, and the phone numbers are reserved for fiction.

### test_fact_loss.py

```python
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
```

### make_copies.py: the changed copies

```python
"""Write two changed copies of assignment1-harness's compaction.py. The original is only read, never changed.

    copies/no_cuts.py   the two cuts before the summary are gone, nothing else
    copies/split.py     no cuts, long text summarized in pieces, tool results summarized too, larger summary, failure is announced
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = Path.home() / "assignment1-harness/cs329z_hw1/agent/compaction.py"

MESSAGE_CUT = '''        if len(text) > 1200:
            text = text[:1200] + " ...[truncated]"
'''
MIDDLE_CUT = '''    if len(transcript_blob) > 24_000:
        transcript_blob = transcript_blob[:12_000] + "\\n...[middle omitted]...\\n" + transcript_blob[-12_000:]
'''
ONE_CALL = '''    try:
        summary = aux_lm([
            {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
            {"role": "user", "content": transcript_blob},
        ])
    except OutputTruncated as exc:
        summary = exc.text
    except Exception:
        summary = ""

    summary = (summary or "").strip() or "Earlier turns summarized."
'''
PIECES = '''    # One call per piece. Pieces end at a line break where there is one, so that a fact on one line stays whole.
    pieces, rest = [], transcript_blob
    while rest:
        end = len(rest) if len(rest) <= 24_000 else (rest.rfind("\\n", 1, 24_000) + 1 or 24_000)
        pieces.append(rest[:end])
        rest = rest[end:]
    parts = []
    for number, piece in enumerate(pieces, start=1):
        try:
            part = (aux_lm([
                {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
                {"role": "user", "content": piece},
            ]) or "").strip()
        except Exception:
            part = ""
        parts.append(part or f"[SUMMARY FAILED for part {number} of {len(pieces)}: what was said there is missing. Say so, don't guess.]")
    summary = "\\n".join(parts)
'''
TIER_1 = "    for i in range(1, protect_from):\n"
SMALL_CAP = "summary_cap = min(350, max(100, context_budget // 8))"
LARGE_CAP = "summary_cap = max(100, context_budget // 4)"


def change(text: str, *pairs: tuple[str, str]) -> str:
    for old, new in pairs:
        assert text.count(old) == 1, f"compaction.py has changed, not found exactly once: {old!r}"
        text = text.replace(old, new)
    return text


if __name__ == "__main__":
    source = SOURCE.read_text()
    (HERE / "copies").mkdir(exist_ok=True)
    cuts = ((MESSAGE_CUT, ""), (MIDDLE_CUT, ""))
    (HERE / "copies/no_cuts.py").write_text(change(source, *cuts))
    (HERE / "copies/split.py").write_text(change(
        source, *cuts, (ONE_CALL, PIECES), (SMALL_CAP, LARGE_CAP),
        (TIER_1, "    for i in ():  # tool results are no longer emptied before the summary\n")))
```

### harness_tests_with_split.py: your own tests against the split copy

```python
"""Run assignment1-harness's own compaction tests with the changed copy in place of its compact_messages. In memory only."""
import importlib.util, os, sys
from pathlib import Path
import pytest

HARNESS = Path.home() / "assignment1-harness"
spec = importlib.util.spec_from_file_location("split", Path(__file__).resolve().parent / "copies/split.py")
split = importlib.util.module_from_spec(spec)
spec.loader.exec_module(split)
sys.path.insert(0, str(HARNESS))
os.chdir(HARNESS)
from cs329z_hw1 import adapters
adapters.compact_messages = split.compact_messages
sys.exit(pytest.main(["-p", "no:cacheprovider", "-q", "-m", "not live", "tests/test_compaction.py"]))
```

Its output:

```
......                                                                   [100%]
```
