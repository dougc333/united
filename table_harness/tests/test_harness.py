"""Free tests of the page loop, the agent and the joining: scripted replies, made-up pages, no PDF and no model. Run: python tests/test_harness.py"""
import json
import sys
import tempfile
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME))
import run as runner  # noqa: E402
from table_harness import adapters as A  # noqa: E402
from table_harness.agent.session import State, context, tokens_in  # noqa: E402
from table_harness.agent.tools import Refused  # noqa: E402
from table_harness.blocks import QUESTIONS, finish  # noqa: E402
from table_harness.llm import Cached, NotLive, Plan, PlanUsed, ScriptedLM  # noqa: E402
from table_harness.pictures import image, say  # noqa: E402
from table_harness.pipelines import check_spec  # noqa: E402
from table_harness.types import HarnessConfig, Issue  # noqa: E402

PROMPTS = {k: {**v, "model": k} for k, v in runner.prompts().items()}
SPECS = check_spec.load(HOME / "specs" / "tables")
FAQ = ["Frequently asked questions", "Answers"]
GOOD = [FAQ, ["Who is covered?", "Every member"], ["What is the copay?", "$15 per visit"]]
SWAPPED = [FAQ, ["Who is covered?", "$15 per visit"], ["What is the copay?", "Every member"]]
HOLE = [FAQ, ["Who is covered?", "Every member"], ["What is the copay?", ""]]


class FakePage:
    stored = seen = "Frequently asked questions Answers Who is covered? Every member What is the copay? $15 per visit"
    words = [[.1, .1, .2, .12, "Who"], [.6, .1, .7, .12, "Every"]]

    def whole(self):
        return [say("The page:"), image("AAAA")]

    def view(self, area):
        return image("BBBB")

    def words_in(self, area):
        return [w for w in self.words if area[0] <= w[0] <= area[2]]


def table(rows):
    return finish([{"type": "table", "rows": rows}])


def reading(rows):
    return json.dumps({"language": "en", "blocks": [{"type": "table", "rows": rows}]})


def verdict(*issues):
    return json.dumps({"answers": {q: "ok" for q in QUESTIONS}, "issues": list(issues)})


def wrong(printed="Every member", why="the answers are in the wrong rows", question="table_cells"):
    return {"question": question, "block": "b1", "printed": printed, "shown": "", "why": why, "serious": True}


def call(name, **args):
    return f"A thought.\n<tool_call>{json.dumps({'name': name, 'args': args})}</tool_call>"


def page(start, reader=(), judge=(), agent=(), done=0, **config):
    lms = [ScriptedLM(x) for x in (reader, judge, agent)]
    r = A.run_page("p", FakePage(), table(start), SPECS, PROMPTS, HarnessConfig(**config), *lms, readings_done=done)
    return r, lms


def refused(blocks, *edits, printed=FakePage.seen):
    try:
        A.apply_edits(blocks, list(edits), printed)
    except Refused as e:
        return str(e)
    return ""


# ---- the page loop ----

def test_right_page_passes_with_one_call():
    r, lms = page(GOOD, judge=[verdict()])
    assert (r.status, r.calls, len(r.rounds)) == ("passed", 1, 1)


def test_read_again_until_no_error():
    r, lms = page(SWAPPED, reader=[reading(GOOD)], judge=[verdict(wrong()), verdict()])
    assert r.status == "passed" and r.blocks[0]["rows"] == GOOD and len(r.rounds) == 2
    assert "wrong rows" in lms[0].seen[0][1][-1]["text"]                                  # the reader is told the error
    assert "wrong rows" not in json.dumps(lms[1].seen[1][1])                              # the judge isn't


def test_spec_error_saves_the_first_judge_call():
    r, lms = page(HOLE, reader=[reading(GOOD)], judge=[verdict()])
    assert r.status == "passed" and len(lms[1].seen) == 1


def test_page_with_open_spec_error_never_passes():
    r, _ = page(HOLE, judge=[verdict(wrong(question="words", printed="x"))] * 3, reader=[reading(HOLE)] * 2, agent_rounds=0)
    assert r.status == "flagged" and any(i.question == "spec" for i in r.open_issues)


def test_exception_in_the_pdf_becomes_a_waiver_candidate():
    r, _ = page(HOLE, reader=[reading(HOLE)], judge=[verdict()])
    assert r.status == "passed" and len(r.waiver_candidates) == 1


def test_cut_off_reply_is_asked_again():
    r, lms = page(SWAPPED, reader=[reading(GOOD)[:60], reading(GOOD)], judge=[verdict(wrong()), verdict()])
    assert r.status == "passed" and len(lms[0].seen) == 2


def test_unreadable_verdict_is_never_a_pass():
    r, _ = page(GOOD, judge=["looks fine", "", '{"answers": {}}'])
    assert (r.status, r.reason) == ("flagged", "unreadable")


def test_false_claim_is_dropped():
    r, _ = page(GOOD, judge=[verdict({"question": "complete", "block": "b1", "printed": "Every member", "shown": "", "why": "missing", "serious": True})])
    assert r.status == "passed"


def test_missing_words_that_stand_elsewhere_too_are_not_a_false_claim():
    class Twice(FakePage):
        stored = seen = FakePage.seen + " Is there a limit? $15 per visit"
    claim = {"question": "complete", "block": "b1", "printed": "$15 per visit", "shown": "", "why": "the second one is missing", "serious": True}
    r = A.run_page("p", Twice(), table(GOOD), SPECS, PROMPTS, HarnessConfig(readings=0, agent_rounds=0), None, ScriptedLM([verdict(claim)]), None)
    assert r.status == "flagged"


def test_minor_errors_do_not_hold_a_page():
    r, _ = page(GOOD, judge=[verdict({**wrong(question="levels"), "serious": False})])
    assert r.status == "passed"


def test_calls_are_limited():
    r, _ = page(SWAPPED, judge=[verdict(wrong())] * 9, reader=[reading(SWAPPED)] * 9, max_calls=3)
    assert (r.reason, r.calls) == ("max_calls", 3)


# ---- the agent ----

FIX = call("edit", edits=[{"do": "cell", "block": "b1", "row": 1, "col": 1, "text": "Every member"}, {"do": "cell", "block": "b1", "row": 2, "col": 1, "text": "$15 per visit"}])


def test_agent_repairs_and_a_judge_decides():
    r, lms = page(SWAPPED, done=2, judge=[verdict(wrong()), verdict()], agent=[call("view", area=[0, 0, 1, .5]), FIX, call("submit")])
    assert r.status == "passed" and r.blocks[0]["rows"] == GOOD
    assert [t["status"] for t in r.transcript if t["type"] == "tool_result"] == ["ok"] * 3
    assert "Every member" not in json.dumps([x for x in lms[1].seen[1][1] if "claim" in x.get("text", "")])


def test_agent_can_not_pass_a_page_itself():
    r, _ = page(SWAPPED, done=2, judge=[verdict(wrong())], agent=[call("submit")])
    assert (r.status, r.reason) == ("flagged", "no_progress")


def test_agent_that_gives_up():
    r, _ = page(SWAPPED, done=2, judge=[verdict(wrong())], agent=[FIX, call("give_up", reason="no")])
    assert (r.status, r.reason) == ("flagged", "gave_up") and r.blocks[0]["rows"] == SWAPPED      # unchecked edits are not kept


def test_malformed_three_times():
    r, _ = page(SWAPPED, done=2, judge=[verdict(wrong())], agent=["I am done", "<tool_call>{</tool_call>", call("view", area=[0, 0, 1, 1]) * 2])
    assert (r.status, r.reason) == ("flagged", "malformed")


def test_bad_calls_come_back_as_results():
    r, _ = page(SWAPPED, done=2, judge=[verdict(wrong())],
                agent=[call("run_terminal", command="ls"), call("view", area=[0, 0]), call("view", area=[.5, 0, .1, 1]), call("show", block=5), call("give_up", reason="x")])
    assert [t["status"] for t in r.transcript if t["type"] == "tool_result"] == ["unknown_tool", "invalid_args", "denied", "invalid_args", "ok"]


def test_going_in_a_circle_stops():
    back = call("edit", edits=[{"do": "rows", "block": "b1", "rows": SWAPPED}])
    r, _ = page(SWAPPED, done=2, judge=[verdict(wrong()), verdict(wrong(printed="x", why="other"))], agent=[FIX, call("submit"), back, call("submit")])
    assert (r.status, r.reason) == ("flagged", "no_progress")


def test_dispute_goes_to_a_fresh_judge_once():
    no, yes = json.dumps({"claim_is_right": False, "why": "it is there"}), json.dumps({"claim_is_right": True, "why": "it is wrong"})
    ask = call("dispute", issue="j1", evidence="look", area=[0, 0, 1, 1])
    r, lms = page(GOOD, done=2, judge=[verdict(wrong()), no, verdict(wrong())], agent=[ask])
    assert r.status == "passed"                                                            # the same claim doesn't come back
    r, _ = page(GOOD, done=2, judge=[verdict(wrong()), yes], agent=[ask, ask, call("submit")])
    assert (r.status, r.reason) == ("flagged", "disputed")
    assert [t["status"] for t in r.transcript if t["type"] == "tool_result"] == ["ok", "denied", "ok"]


def test_context_stays_in_its_budget():
    s = State(table(SWAPPED), [Issue("j1", "table_cells", "b1", "Every member", "", "KEEP THIS ERROR", True)])
    log = [{"text": f"step {n} " + "x" * 3000, "images": [image("C")]} for n in range(12)]
    got = context(FakePage(), s, log, 12_000)
    assert tokens_in(got) <= 12_000 and "KEEP THIS ERROR" in json.dumps(got) and "step 11 " + "x" * 3000 in json.dumps(got)
    assert len(log[0]["text"]) > 3000 and log[0]["images"]                                 # the record itself isn't cut


# ---- edits ----

def test_edits_that_lose_or_invent_are_refused():
    b = table(GOOD)
    assert "would be lost" in refused(b, {"do": "delete_row", "block": "b1", "row": 2})
    assert "not printed" in refused(b, {"do": "cell", "block": "b1", "row": 2, "col": 1, "text": "$15 per visit $99"})
    assert "not printed" in refused(b, {"do": "cell", "block": "b1", "row": 2, "col": 1, "text": "$15 per visit $99", "sign": True})
    assert "not printed" in refused(b, {"do": "cell", "block": "b1", "row": 2, "col": 1, "text": "$15 per visit better"})
    assert refused(b, {"do": "cell", "block": "b1", "row": 2, "col": 1, "text": "$15 per visit (green: better)", "sign": True}) == ""
    assert "above" in refused(b, {"do": "cell", "block": "b1", "row": 0, "col": 0, "text": "^^"})
    assert "no block" in refused(b, {"do": "delete_block", "block": "b9"})
    assert b[0]["rows"] == GOOD


def test_a_row_can_move_in_one_call():
    b = A.apply_edits(table(GOOD), [{"do": "delete_row", "block": "b1", "row": 2}, {"do": "insert_row", "block": "b1", "row": 1, "cells": GOOD[2]}], FakePage.seen)
    assert b[0]["rows"] == [GOOD[0], GOOD[2], GOOD[1]]


def test_garbled_text_layer_still_protects_words():
    assert "would be lost" in refused(table(GOOD), {"do": "delete_row", "block": "b1", "row": 2}, printed="")


# ---- joining ----

COLS = ["Service", "What you pay"]
AT = lambda rows, i="b1": {"type": "table", "id": i, "text": "", "rows": rows, "box": [50, 50, 500, 700]}  # noqa: E731
ONE, TWO, THREE = [AT([COLS, ["Lab work", "$5"], ["Doctor visit", "$20 for each visit with a"]])], [AT([COLS, ["", "specialist in the network"], ["X-ray", "$30"]])], [AT([COLS, ["Hospital", "$200"]])]


def test_three_pages_and_a_cut_row():
    j = A.run_join_document({1: ONE, 2: TWO, 3: THREE})
    assert not j.problems and len(j.tables) == 1 and j.tables[0]["pages"] == [1, 2, 3]
    assert j.tables[0]["rows"] == [COLS, ["Lab work", "$5"], ["Doctor visit", "$20 for each visit with a specialist in the network"], ["X-ray", "$30"], ["Hospital", "$200"]]


def test_flagged_page_leaves_a_gap():
    j = A.run_join_document({1: ONE, 2: TWO, 3: THREE}, flagged=[2])
    assert [t["pages"] for t in j.tables] == [[1], [3]] and j.gaps == [{"page": 2, "table_before": True, "table_after": True}]


def test_other_table_is_not_joined():
    j = A.run_join_document({1: ONE, 2: [AT([["Drug", "Tier"], ["Aspirin 81 mg tablet, chewable", "Tier 1, preferred generic"]])]})
    assert len(j.tables) == 2 and not j.problems


def test_known_limit_short_table_with_equal_edges():
    """Known limit: a new table whose cells are all as short as its heading, with the same edges as the table before, is taken for its continuation. No row is lost."""
    j = A.run_join_document({1: ONE, 2: [AT([["Drug", "Tier"], ["Aspirin", "1"]])]})
    assert len(j.tables) == 1 and not j.problems and j.tables[0]["rows"][-2:] == [["Drug", "Tier"], ["Aspirin", "1"]]


# ---- runs: saved replies, going on, limits ----

def setup(n=3):
    d = Path(tempfile.mkdtemp())
    (d / "blocks.json").write_text(json.dumps(table(SWAPPED)))
    return d / "run", [{"pdf": "x", "page": k + 1, "document": "doc", "folder": str(d), "readings_done": 0} for k in range(n)]


def go(folder, rows, reader, judge):
    return runner.run_pages(rows, folder, {"reader": reader, "judge": judge, "agent": None}, PROMPTS, SPECS, HarnessConfig(), open_page=lambda pdf, n: FakePage())


def test_stopped_run_goes_on_without_paying_twice():
    folder, rows = setup()

    def used_up(system, content):
        raise PlanUsed("80%")
    done, why = go(folder, rows, ScriptedLM([reading(GOOD)]), ScriptedLM([verdict(wrong()), used_up]))
    assert not done and "80%" in why
    reader, judge = ScriptedLM([reading(GOOD)] * 2), ScriptedLM([verdict(), verdict(wrong()), verdict(), verdict(wrong()), verdict()])
    done, why = go(folder, rows, reader, judge)
    assert len(done) == 3 and not why and not judge.replies and not reader.replies
    with open(folder / "records.jsonl", "a") as f:
        f.write('{"page_id": "doc:9", "stat')                                              # killed while writing
    assert len(go(folder, rows, None, None)[0]) == 3
    assert not list(folder.rglob("*.part"))


def test_nothing_is_sent_without_live():
    done, why = go(*setup(1), None, None)
    assert not done and why.startswith("NotLive")


def test_same_question_twice_is_two_replies():
    lm = Cached(tempfile.mkdtemp(), "m", ScriptedLM(["one", "two"]))
    assert [lm("s", []), lm("s", [])] == ["one", "two"]
    again = Cached(lm.folder, "m")
    assert [again("s", []), again("s", [])] == ["one", "two"]
    try:
        again("s", [])
        raise AssertionError("must not answer")
    except NotLive:
        pass


def test_plan_limit_and_api_key():
    ev = lambda u: json.dumps({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": u}, "seven_day": {"utilization": .1}}}})  # noqa: E731
    p = Plan(0.80)
    p.read(ev(.5) + "\n" + json.dumps({"type": "result", "result": "hi", "usage": {"output_tokens": 3}}), "m", 1)
    assert not p.stop and p.rows[0]["out"] == 3
    p.read(ev(.81), "m", 1)
    for q in (p, Plan(0.80)):
        try:
            if q is not p:
                q.read(json.dumps({"type": "system", "apiKeySource": "ANTHROPIC_API_KEY"}), "m", 1)
            q.ask("m", "s", [])
            raise AssertionError("must stop")
        except PlanUsed:
            pass


if __name__ == "__main__":
    import traceback
    bad = 0
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            try:
                f()
                print("ok  ", name)
            except Exception:  # noqa: BLE001
                bad += 1
                print("FAIL", name)
                traceback.print_exc(limit=-2)
    sys.exit(bool(bad))
