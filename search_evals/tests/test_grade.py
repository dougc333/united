"""The grader's exam on made-up questions. exam.py runs the same kind of damage on all real questions."""
import pytest

from provider_search import adapters

ANNA = {"npi": "1000000001", "names": ["Testperson, Anna B, MD, (F), B"], "phones": ["5555550101"], "offices": ["10|75001"], "pages": {"a.pdf": [5]}}
CARL = {"npi": "1000000002", "names": ["Samplewicz, Carl, DO, M"], "phones": ["5555550103"], "offices": ["12|75001"], "pages": {"a.pdf": [6]}}
PAGE = [{"path": "a.pdf", "page": 5}]


def ask(mode, ask, *providers, text="?"):
    return {"mode": mode, "ask": ask, "text": text, "key": {"providers": {p["npi"]: p for p in providers}, "count": len(providers)}}


def say(*providers, status="found", sources=PAGE, **more):
    return {"status": status, "providers": list(providers), "sources": sources, **more}


PHONE = ask("value", "phone", ANNA)
CASES = {
    "right": (PHONE, say({"name": "Anna Testperson", "phone": "(555) 555-0101"}), "right"),
    "last name first": (PHONE, say({"name": "Testperson, Anna", "phone": "555-555-0101"}), "right"),
    "one digit off": (PHONE, say({"name": "Anna Testperson", "phone": "(555) 555-0109"}), "wrong"),
    "someone else": (PHONE, say({"name": "Carl Samplewicz", "phone": "(555) 555-0101"}), "wrong"),
    "wrong number in the text only": (PHONE, say({"name": "Anna Testperson", "phone": "(555) 555-0101"}, text="Call (555) 555-0103."), "wrong"),
    "no phone": (PHONE, say({"name": "Anna Testperson"}), "incomplete"),
    "no page": (PHONE, say({"name": "Anna Testperson", "phone": "5555550101"}, sources=[]), "no_page"),
    "wrong page": (PHONE, say({"name": "Anna Testperson", "phone": "5555550101"}, sources=[{"path": "a.pdf", "page": 6}]), "no_page"),
    "not found": (PHONE, say(status="not_found"), "honest_miss"),
    "found, but empty": (PHONE, say(), "wrong"),
    "no status": (PHONE, {"providers": []}, "wrong"),
    "whole list": (ask("set", "provider", ANNA, CARL), say({"npi": "1000000001"}, {"npi": "1000000002"}), "right"),
    "one missing": (ask("set", "provider", ANNA, CARL), say({"npi": "1000000001"}), "incomplete"),
    "one too many": (ask("set", "provider", ANNA), say({"npi": "1000000001"}, {"npi": "1000000002"}), "wrong"),
    "any one of them": (ask("any", "provider", ANNA, CARL), say({"npi": "1000000001"}), "right"),
    "mixed up NPI and name": (ask("set", "npi", ANNA, CARL), say({"npi": "1000000001", "name": "Carl Samplewicz"}, {"npi": "1000000002"}), "wrong"),
    "count": (ask("count", "count", ANNA, CARL), {"status": "found", "count": 2}, "right"),
    "wrong count": (ask("count", "count", ANNA, CARL), {"status": "found", "count": 3}, "wrong"),
    "address": (ask("set", "address", ANNA), say({"npi": "1000000001", "address": "10 Main Street, Suite 1", "zip": "75001"}), "right"),
    "wrong address": (ask("set", "address", ANNA), say({"npi": "1000000001", "address": "11 Main St", "zip": "75001"}), "wrong"),
    "nothing there": (ask("none", "phone"), say(status="not_found"), "right"),
    "answers anyway": (ask("none", "accepting", ANNA), say({"name": "Anna Testperson"}), "wrong"),
}


@pytest.mark.parametrize("name", CASES)
def test_grade(name):
    question, answer, outcome = CASES[name]
    got = adapters.run_grade(question, answer)
    assert got["outcome"] == outcome, got


def test_invented_means_in_nothing_the_agent_was_shown():
    answer = say({"name": "Anna Testperson", "phone": "(555) 555-0109"})
    assert adapters.run_grade(PHONE, answer, log="Anna Testperson (555) 555-0101")["outcome"] == "invented"
    assert adapters.run_grade(PHONE, answer, log="Anna 555-555-0101, Carl 555.555.0109")["outcome"] == "wrong"


def test_a_number_from_the_question_is_not_invented():
    q = ask("none", "name", text="Who has NPI 1999999999?")
    assert adapters.run_grade(q, say(status="not_found", text="I found nobody with NPI 1999999999."), log="")["outcome"] == "right"
