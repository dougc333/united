"""The agent's loop, its tools and the call format, with scripted replies."""
import json

import pytest

from provider_search import adapters
from provider_search.agent import protocol
from provider_search.agent.lm import OutputTruncated, ScriptedLM
from provider_search.agent.session import Config, Session
from provider_search.agent.tools import provider_tools, run_tool

ANSWER = {"status": "found", "providers": [{"npi": "1000000001", "phone": "(555) 555-0101"}], "sources": [{"path": "a.pdf", "page": 5}], "text": "(555) 555-0101"}


def call(name, **args):
    return {"tool_call": {"name": name, "args": args}}


def ask(con, script, message="What is the phone number of Anna Testperson in Springfield, TX?", **config):
    return adapters.run_agent_session(ScriptedLM(script), con, message, **config)


@pytest.mark.parametrize("args", [{}, {"a": 1, "b": 1.0, "c": True, "d": "1"}, {"text": 'say <TOOL_CALL>{"name": "x", "args": {}}</TOOL_CALL>'}, {"é": "ñ\n\"quote\""}])
def test_a_written_call_is_read_back(args):
    got = protocol.parse(protocol.format_call("search_providers", args, "Looking."))
    assert (got.text, got.call, got.error) == ("Looking.", {"name": "search_providers", "args": args}, None)
    assert json.dumps(got.call["args"]) == json.dumps(args)


def test_a_call_cut_off_anywhere_never_becomes_another_call():
    whole = protocol.format_call("get_provider", {"npi": "1000000001"}, "Looking.")
    for i in range(len(whole)):
        got = protocol.parse(whole[:i])
        assert got.call is None
        assert got.error or protocol.START not in whole[:i]


@pytest.mark.parametrize("bad", ['<TOOL_CALL>{"name": 1, "args": {}}</TOOL_CALL>', '<TOOL_CALL>[1]</TOOL_CALL>', '<TOOL_CALL></TOOL_CALL>',
                                 '<TOOL_CALL>{"name": "a", "args": {}}</TOOL_CALL><TOOL_CALL>{"name": "b", "args": {}}</TOOL_CALL>'])
def test_bad_calls_give_an_error_and_run_nothing(bad):
    got = protocol.parse(bad)
    assert got.call is None and got.error


def test_the_instructions_name_every_tool_and_parameter(con):
    tools = provider_tools(con)
    text = protocol.render(tools)
    assert all(t.name in text and all(p in text for p in t.parameters["properties"]) for t in tools)


def test_search_then_answer(con):
    lm = ScriptedLM([call("search_providers", text="Anna Testperson Springfield TX"), call("answer", **ANSWER)])
    s = Session(lm, con, Config())
    r = s.send("What is the phone number of Anna Testperson?")
    assert (r.status, r.answer) == ("done", ANSWER)
    assert "Tool search_providers returned:" in lm.calls[1][-1]["content"]
    assert "(555) 555-0101" in lm.calls[1][-1]["content"] and "a.pdf page 5" in lm.calls[1][-1]["content"]
    assert "555-0101" in s.log() and "status" not in s.log()          # the log holds what was shown, not what the agent said


def test_tools_give_totals_and_say_when_a_list_is_incomplete(con):
    run = lambda name, **a: run_tool(provider_tools(con), name, a)  # noqa: E731
    status, text = run("filter_providers", specialty="cardiology", city="Springfield", state="TX", limit=1)
    assert status == "ok" and text.startswith("2 providers in total, 1 shown. INCOMPLETE")
    assert "INCOMPLETE" not in run("filter_providers", specialty="cardiology", city="Springfield", state="TX")[1]
    assert "2 offices in total" in run("get_provider", npi="1000000001")[1]
    assert run("get_provider", npi="1999999999")[1] == "NPI 1999999999 is in no directory."
    assert "Names that hold these words: cardiology" in run("filter_providers", specialty="cardio")[1]
    assert run("search_providers", text="zzzzqqq")[1] == "No results."


@pytest.mark.parametrize("name, args, status", [("delete_all", {}, "unknown_tool"), ("get_provider", {}, "invalid_args"), ("get_provider", {"npi": 5}, "invalid_args"),
                                                ("filter_providers", {}, "invalid_args"), ("filter_providers", {"color": "red"}, "invalid_args"), ("answer", {"text": "x"}, "invalid_args")])
def test_wrong_calls_become_messages(con, name, args, status):
    assert run_tool(provider_tools(con), name, args)[0] == status


def test_a_wrong_answer_form_can_be_corrected(con):
    r = ask(con, [call("answer", text="no status"), call("answer", status="unclear", text="I don't know.")])
    assert r.answer["status"] == "unclear" and [c["status"] for c in r.calls] == ["invalid_args", "ok"]


def test_limits_end_a_bad_run(con):
    again = call("search_providers", text="cardiology")
    assert ask(con, [again] * 9, max_turns=5).status == "max_turns"
    assert ask(con, [again] * 9, token_budget=1500).status == "token_budget"
    assert ask(con, ["<TOOL_CALL>{"] * 3).status == "malformed"
    assert ask(con, ["<TOOL_CALL>{", "<TOOL_CALL>{", again, "<TOOL_CALL>{", "Done."]).status == "done"       # a good reply starts the count again


def test_a_cut_off_reply_is_reported_to_the_model(con):
    def cut(messages):
        raise OutputTruncated("Let me")
    lm = ScriptedLM([cut, "Fine."])
    assert Session(lm, con, Config()).send("Hello").text == "Fine."
    assert "cut off" in lm.calls[1][-1]["content"]


def test_a_copy_goes_on_alone(con):
    s = Session(ScriptedLM(["Hi."]), con, Config(version="D"))
    s.send("Hello")
    before = json.dumps([s.messages, s.transcript])
    other = s.fork(ScriptedLM([call("remember", fact="Only Texas"), "Saved it."]))
    other.send("Only Texas, please")
    assert json.dumps([s.messages, s.transcript]) == before
    assert (s.compactor.notes, other.compactor.notes) == ([], ["Only Texas"])


def test_steps_arrive_one_by_one(con):
    from provider_search.stream import stream
    s = Session(ScriptedLM([call("search_providers", text="Anna Testperson"), call("answer", **ANSWER)]), con_any(con), Config())
    events = list(stream(s, "Phone of Anna Testperson?"))
    assert [e["type"] for e in events] == ["user", "assistant", "tool", "assistant", "answer", "end"]
    assert events[1]["call"]["name"] == "search_providers" and events[-1]["answer"] == ANSWER and events[:-1] == s.transcript
    assert [e["type"] for e in stream(s, "One more")][-1] == "failed"               # the script is over; the front end is told


def con_any(con):
    from pathlib import Path
    from provider_search.data import read_only
    return read_only(Path(con.execute("pragma database_list").fetchone()["file"]), any_thread=True)


def test_the_rules_answer_without_a_model(con):
    from provider_search.agent.rules import Rules
    ask = lambda m: Session(Rules(), con, Config(search="everyday")).send(m).answer  # noqa: E731
    assert ask("What is the phone number of Carl Samplewicz in Springfield, TX?")["providers"][0]["phone"] == "(555) 555-0103"
    assert ask("How many different cardiology providers are listed in Springfield, TX?")["count"] == 2
    assert {p["npi"] for p in ask("I need a heart doctor in Springfield, TX. Who can I call?")["providers"]} == {"1000000001", "1000000002"}
    assert ask("Who is the provider with NPI 1999999999?")["status"] == "not_found"
    assert ask("What is the phone number of Carl Samplewicz in Shelbyville, TX?")["status"] == "not_found"


@pytest.mark.parametrize("path, cover, plan", [
    ("x/ca-pd/E1.pdf", "Provider DIRECTORY Orange County UnitedHealthcare Core Summer", "California commercial: UnitedHealthcare Core"), ("x/ca-pd/E1.pdf", "SignatureValueTM Harmony HMO California", "California commercial: UnitedHealthcare SignatureValue Harmony"), ("x/ca-pd/E1.pdf", "Summer", "California commercial, plan name not found"),
    ("x/TX-Star-Plus-Provider-Directory-Dallas.pdf", "", "TX state plan, UnitedHealthcare Community Plan: STAR+PLUS"), ("x/VA-Provider-Directory-West.pdf", "", "VA state plan, UnitedHealthcare Community Plan"), ("x/other.pdf", "", "")])
def test_plan_of_a_directory(path, cover, plan):
    from provider_search.pipelines.plans import plan_of
    assert plan_of(path, cover) == plan


def test_people_without_an_npi_are_not_counted_as_sure(tmp_path):
    from provider_search.data import read_only
    from tests.conftest import make_directory
    row = lambda name, npi, street: (name, npi, "Cardiology", street, "Springfield", "TX", "75001", "(555) 555-0101", "", "", "", "a.pdf", 1)  # noqa: E731
    adapters.run_build_index([make_directory(tmp_path / "p.db", [row("Testperson, Anna, MD, F", "", "1 Main St"), row("Testperson, Anna, MD, F", "", "2 Oak St"), row("Samplewicz, Carl, DO, M", "1000000002", "3 Elm St")])], tmp_path / "i.db")
    con = read_only(tmp_path / "i.db")
    got = adapters.run_filter(con, {"city": "Springfield", "state": "TX"})
    assert (got["total"], got["no_npi"], got["at_least"]) == (3, 2, 2)
    assert "NOT AN EXACT COUNT" in run_tool(provider_tools(con), "filter_providers", {"city": "Springfield", "state": "TX"})[1]


def test_an_entry_shows_the_plans_of_all_its_directories(con, monkeypatch):
    from provider_search.pipelines import plans
    monkeypatch.setattr(plans, "load", lambda: {"a.pdf": "Plan A", "b.pdf": "Plan B"})
    assert "plan: Plan A; Plan B" in run_tool(provider_tools(con), "get_provider", {"npi": "1000000001"})[1]


def test_the_cache_changes_nothing(con):
    seen = {}
    first, second = ([m["content"] for m in s.messages] for s in [Session(ScriptedLM([call("search_providers", text="cardiology"), "Ok."]), con, Config(cache=seen)) for _ in range(2)] if s.send("x"))
    assert first == second and len(seen) == 1


@pytest.mark.parametrize("words", ["heart doctor", "cardiologist", "Heart Specialist"])
def test_everyday_words(con, words):
    query = f"I need a {words} in Springfield, TX. Who can I call?"
    names = lambda v: {con.execute("select name from records where id=?", (i,)).fetchone()[0].split(",")[0] for i, _ in adapters.run_search(con, query, 10, v)}  # noqa: E731
    assert names("everyday") == {"Testperson", "Samplewicz"}


def test_everyday_words_leave_names_alone(con):
    for query in ("Anna Testperson", "Dr. Skinner in Springfield, TX", "Heart Hospital", "Call, Peter"):
        assert adapters.run_search(con, query, 10, "everyday") == adapters.run_search(con, query, 10, "better")
