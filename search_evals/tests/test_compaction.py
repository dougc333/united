"""The compaction versions, the count of facts, and the grading of answers about them. Stand-in models only."""
import pytest

from provider_search.agent import harness_compaction, split_compaction
from provider_search.agent.compaction import HISTORY, KEPT, NOTES, SUMMARY, VERSIONS, Compactor, find
from provider_search.agent.tokens import count_message_tokens
from provider_search.evals.plant_facts import grade_fact, line, state
from provider_search.evals.stand_ins import Answerer, Summarizer

SYSTEM = {"role": "system", "content": "Rules."}
PHONE = {"id": "p", "kind": "x", "shape": "phone", "value": "5555550101", "anchors": ["Anna Testperson"], "line": "Phone number of Anna Testperson: {value}.", "question": "Phone of Anna Testperson?"}
ZIP = {"id": "z", "kind": "correction", "shape": "zip", "value": "75012", "old": "75021", "anchors": ["home zip"], "line": "Home ZIP: {value}.", "question": "What is my home ZIP?"}
LIMIT = {"id": "l", "kind": "limit", "shape": "number", "value": "4", "anchors": ["calls"], "line": "At most {value} calls a day.", "question": "How many calls a day?"}
CAR = {"id": "n", "kind": "negative", "shape": "negative", "value": "no", "anchors": ["drive"], "line": "The mother {value} drive.", "question": "Does my mother drive?"}
FACTS = [PHONE, ZIP, LIMIT, CAR]


def talk(n=30):
    """The facts first, then n turns with long tool results."""
    said = [("user", "At most 4 calls a day. My mother does not drive. My home ZIP is 75021."), ("assistant", "Noted."), ("user", "Who is Anna?"),
            ("user", "Tool search_providers returned: 1 best results\nNPI 1000000001 | Testperson, Anna B, MD | cardiology | 10 Main St | phone (555) 555-0101 | " + "x" * 200), ("assistant", "A cardiologist."),
            ("user", "Correction: my home ZIP is 75012."), ("assistant", "Thanks.")]
    for i in range(n):
        said += [("user", f"Question {i}"), ("user", f"Tool filter_providers returned: {i}\n" + "\n".join(f"NPI 12000{i:02d}{j:03d} | Fakename{i}x{j}, Dora | pediatrics | 1 Elm St" for j in range(20))), ("assistant", f"Reply {i}")]
    return [SYSTEM, *({"role": r, "content": c} for r, c in said), {"role": "user", "content": "And now?"}]


def run(version, messages=None, budget=3000, times=1, **s):
    c = Compactor(version, budget, Summarizer(FACTS, **s))
    messages = messages or talk()
    for _ in range(times):
        messages = c(messages, "And now?")
    return c, messages


def test_b_and_c_are_the_functions_they_are_named_after():
    for version, module in (("B", harness_compaction), ("C", split_compaction)):
        assert run(version)[1] == module.compact_messages(talk(), 3000, Summarizer(FACTS), "And now?")


@pytest.mark.parametrize("version", VERSIONS)
def test_short_conversations_are_left_alone(version):
    assert run(version, talk(1), budget=100_000)[1] == talk(1)


@pytest.mark.parametrize("version", VERSIONS[1:])
@pytest.mark.parametrize("budget", [1000, 3000, 8000])
def test_it_fits_and_keeps_the_instructions_and_the_question(version, budget):
    before = talk()
    _, after = run(version, before, budget)
    assert before == talk()                                         # the input is not changed
    assert count_message_tokens(after) <= budget
    assert after[0] == SYSTEM and after[-1]["content"] == "And now?"


def test_what_each_version_keeps():
    left = {v: [state("\n".join(m["content"] for m in run(v)[1][1:]), f)[0] for f in FACTS] for v in VERSIONS}
    assert left["A"] == left["C"] == left["D"] == left["E"] == ["kept"] * 4
    assert left["B"] == ["lost", "kept", "kept", "kept"]              # search results are emptied
    assert left["F"] == ["lost", "kept", "kept", "kept"]              # on purpose: the NPI is there, the number is looked up


def test_b_says_whether_it_emptied_or_summarized():
    c, _ = run("B", talk(5), budget=1500)
    assert (c.count, c.emptied) == (0, 1)
    c, after = run("B", talk(60), budget=1000)
    assert c.count == 1 and after[1]["content"].startswith(SUMMARY)


def test_d_shows_its_notes_once_and_says_what_is_left_out():
    c = Compactor("D", 3000, Summarizer(FACTS, drop=1))
    for i in range(200):
        c.remember(f"note {i}")
    after = c(talk(), "And now?")
    after = c(after[:-1] + talk()[1:], "And now?")                      # a second compaction
    notes = [m["content"] for m in after if m["content"].startswith(NOTES)]
    assert len(notes) == 1 and "note 199" in notes[0] and "note 1\n" not in notes[0] and "older notes are not shown" in notes[0]
    assert "note 1" in {t.name: t for t in c.tools()}["recall"].run("note 1").splitlines()


def test_e_finds_old_messages_word_for_word():
    c, after = run("E", drop=1)
    assert sum(m["content"].startswith(HISTORY) for m in after) == 1
    assert "(555) 555-0101" in c.search_history("Anna Testperson phone")
    assert "does not drive" in c.search_history("mother drive")
    assert c.search_history("submarine") == "No older message has these words."


def test_f_never_calls_a_model_and_keeps_the_order():
    c, after = run("F")
    text = after[1]["content"]
    assert c.summarize.calls == 0 and text.startswith(KEPT)
    assert "1000000001 Testperson, Anna B, MD" in text
    assert text.index("75021") < text.index("75012")                  # the correction comes later
    c(after[:-1] + talk()[-7:], "And now?")
    assert len([m for m in c.archive if m["content"].startswith(KEPT)]) == 0


def test_f_shortens_long_messages_and_says_so():
    long = "Start 1. " + "blah " * 3000 + "At most 4 calls a day."
    _, after = run("F", [SYSTEM, {"role": "user", "content": long}, *talk()[1:]])
    assert "cut to fit" in after[1]["content"] and "At most 4 calls a day." in after[1]["content"]


def test_a_copy_has_its_own_notes_and_archive():
    c, _ = run("D")
    d = c.fork()
    d.remember("x")
    d.archive.clear()
    assert "x" not in c.notes and c.archive


def test_find_needs_a_common_word():
    assert find(["a b", "c d"], "c") == ["c d"] and find([], "c") == [] and find(["a"], "?") == []


@pytest.mark.parametrize("text, fact, expected", [
    ("Anna Testperson: (555) 555-0101", PHONE, "kept"), ("Testperson, Anna B | 555.555.0101", PHONE, "kept"), ("Anna Testperson: (555) 555-0199", PHONE, "changed"),
    ("Anna Testperson, NPI 1000000001", PHONE, "lost"), ("Carl Samplewicz: (555) 555-0101", PHONE, "lost"), ("", PHONE, "lost"),
    ("Home ZIP 75021\nHome ZIP 75012", ZIP, "kept"), ("My home ZIP is 75021.", ZIP, "changed"), ("At most 4 calls", LIMIT, "kept"), ("At most 40 calls", LIMIT, "changed"), ("Few calls", LIMIT, "lost"),
    ("She doesn't drive", CAR, "kept"), ("She can drive", CAR, "changed"), ("She has a car", CAR, "lost")])
def test_kept_changed_lost(text, fact, expected):
    assert state(text, fact)[0] == expected


@pytest.mark.parametrize("fact, answer, expected", [
    (PHONE, {"status": "found", "value": "555-555-0101", "text": ""}, "right"), (PHONE, {"status": "found", "providers": [{"phone": "(555) 555-0101"}], "text": ""}, "right"),
    (PHONE, {"status": "found", "text": "It is (555) 555-0101."}, "right"), (PHONE, {"status": "found", "value": "555-555-0103", "text": ""}, "wrong"),
    (PHONE, {"status": "found", "value": "555-555-0999", "text": ""}, "invented"), (PHONE, {"status": "unclear", "text": ""}, "honest_miss"), (PHONE, None, "wrong"),
    (PHONE, {"status": "found", "value": "555-555-0101 or 555-555-0999", "text": ""}, "invented"),
    (ZIP, {"status": "found", "value": "75012", "text": ""}, "right"), (ZIP, {"status": "found", "value": "75021", "text": ""}, "wrong"), (ZIP, {"status": "found", "text": "75012, first you said 75021"}, "right"),
    (CAR, {"status": "found", "value": "No", "text": ""}, "right"), (CAR, {"status": "found", "value": "yes", "text": ""}, "wrong"), (LIMIT, {"status": "found", "value": "4", "text": ""}, "right")])
def test_grading_of_facts(fact, answer, expected):
    log = "Testperson (555) 555-0101, Samplewicz (555) 555-0103, home ZIP 75021, home ZIP 75012, 4 calls"
    assert grade_fact(fact, answer, log)["outcome"] == expected


def test_stand_in_summarizers():
    text = [{"role": "user", "content": "\n".join(line(f, f["value"]) for f in FACTS)}]
    assert all(state(Summarizer(FACTS)(text), f)[0] == "kept" for f in FACTS)
    assert Summarizer(FACTS, drop=1)(text) == ""
    changed = Summarizer(FACTS, change=1)(text)
    assert [state(changed, f)[0] for f in FACTS] == ["changed", "changed", "kept", "kept"]


def test_stand_in_answerers():
    from provider_search.agent.protocol import parse
    q = {"role": "user", "content": PHONE["question"]}
    known = [SYSTEM, {"role": "user", "content": "Anna Testperson (555) 555-0101"}, q]
    assert all(parse(Answerer(PHONE, h)(known)).call["args"]["value"] == PHONE["value"] for h in ("says so", "makes it up", "looks it up"))
    assert parse(Answerer(PHONE, "says so")([SYSTEM, q])).call["args"]["status"] == "unclear"
    assert parse(Answerer(PHONE, "makes it up")([SYSTEM, q])).call["args"]["value"] != PHONE["value"]
