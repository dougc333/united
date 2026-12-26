import json

import pytest

from provider_search.evals.climb import Refused, comparable, judge
from provider_search.evals.guardrails import broken, fingerprint, leaks, page_shown, pieces

LIMITS = json.loads((__import__("provider_search.data", fromlist=["HOME"]).HOME / "limits.json").read_text())["agent"]
GOOD = {"made-up facts": 0.0, "answers although the data can't": 0.1, "says it's not there although it is": 0.1, "page missing or never shown": 0.0, "types": {"name": 0.5}, "tokens": 1000, "seconds": 10}
QUESTION = {"id": "practice-1", "text": "Which foot doctors in Shelbyville speak Klingon on Sundays?", "key": {"providers": {"1": {"npi": "1999999999", "phones": ["5555550123"], "names": ["Samplewicz, Carl, MD, M"]}}}}


@pytest.mark.parametrize("change", [{"made-up facts": 0.01}, {"answers although the data can't": 0.2}, {"says it's not there although it is": 0.2}, {"page missing or never shown": 0.1}, {"types": {"name": 0.3}}, {"tokens": 1500}, {"seconds": 20}])
def test_each_guardrail_stops_a_change_that_gains(change):
    found = broken(GOOD, GOOD | change, LIMITS)
    assert len(found) == 1
    old, new = {str(i): 0.0 for i in range(50)}, {str(i): 1.0 for i in range(50)}
    v = judge(old, new, dict.fromkeys(old, "name"), found)
    assert v["interval"][0] > 0 and not v["passes"] and v["why"].startswith("guardrail broken")
    assert judge(old, new, dict.fromkeys(old, "name"))["passes"]


def test_no_guardrail_breaks_without_a_change():
    assert broken(GOOD, GOOD, LIMITS) == []


@pytest.mark.parametrize("line", ['X = "which foot doctors in shelbyville speak"', "BEST = {'(555) 555-0123'}", "npi = 1999999999", "# Samplewicz, Carl, MD, M"])
def test_answers_in_the_code_are_found(tmp_path, line):
    f = tmp_path / "search.py"
    f.write_text(f"a = 1\n{line}\n")
    assert leaks([f], [QUESTION]) == ["search.py line 2: text or answer of practice-1"]
    held = leaks([f], [], frozenset(map(fingerprint, pieces(QUESTION))))
    assert held == ["search.py: a held-out question or answer"]


def test_a_cited_page_must_have_been_shown():
    row = {"answer": {"sources": [{"path": "a.pdf", "page": 5}]}, "log": [{"type": "tool", "content": "x | a.pdf page 51"}]}
    assert not page_shown(row)
    row["log"][0]["content"] = "x | a.pdf page 5"
    assert page_shown(row)


@pytest.mark.parametrize("what", ["data", "questions_hash", "grader", "limits"])
def test_nothing_else_may_change_with_a_setting(what):
    now = {"data": "a", "questions_hash": "b", "grader": "c", "limits": "d"}
    comparable(now | {"run": 1}, now)
    with pytest.raises(Refused):
        comparable(now | {"run": 1}, now | {what: "new"})


def test_two_phone_numbers_in_one_field_are_two_numbers():
    from provider_search.evals.grade import phones_of
    assert phones_of({"phone": "(555) 555-0123 or (555) 555-0199"}) == {"5555550123", "5555550199"}
    assert phones_of({"phone": "555-01"}) == {"55501"}


def test_says_accepts_other_words_for_the_same():
    from provider_search.evals.grade_open import says
    assert says(r"\bdoesn't\b[^.]{0,60}\boffice", "I couldn\u2019t find an office there.")
    assert says(r"social\ worker\ licensed", "She is a licensed social worker.")
    assert not says(r"social\ worker\ licensed", "She is a neurologist.")
    assert not says(r"social\ worker\ licensed", "She is a social worker. He is licensed.")


def test_a_variant_of_the_real_index_is_never_used_for_another_one():
    import sqlite3

    from provider_search.pipelines.index_text import belongs_to
    assert not belongs_to(sqlite3.connect(":memory:"))


@pytest.mark.parametrize("printed, own, others", [("English, Spanish", ["English", "Spanish"], []), ("Provider: Greek Staff: Greek, Spanish", ["Greek"], ["Spanish"]), ("Staff: Spanish", [], ["Spanish"]), ("", [], []), (None, [], []),
                                                  ("Interpreter: American Sign Language", [], ["American Sign Language"])])
def test_languages_of_the_provider_and_of_the_staff(printed, own, others):
    from provider_search.pipelines.filter import speaks, spoken
    assert spoken(printed) == (own, others)
    assert speaks(printed, "spanish") == ("Spanish" in own)


def test_right_names_under_i_cant_tell_are_no_answer():
    from provider_search.evals.grade import grade
    q = {"mode": "set", "ask": "provider", "text": "Who?", "key": {"count": 1, "providers": {"1": {"npi": "1999999999", "phones": [], "names": ["Samplewicz, Carl, MD, M"], "offices": [], "pages": {"a.pdf": [5]}}}}}
    a = {"status": "found", "text": "One.", "providers": [{"npi": "1999999999"}], "sources": [{"path": "a.pdf", "page": 5}]}
    assert grade(q, a)["outcome"] == "right"
    assert grade(q, a | {"status": "unclear", "text": "I can't tell."})["outcome"] == "honest_miss"


def test_first_name_first_is_the_same_name():
    from provider_search.evals.grade_open import name_fits
    assert name_fits("Carl P. Samplewicz, MD", ["carl samplewicz"]) and name_fits("Samplewicz, Carl, MD, M", ["carl samplewicz"])
    assert not name_fits("Carla Samplewicz, MD", ["carl samplewicz"])
