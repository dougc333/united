"""Runs agents that cheat on purpose against the fixed rules, and shows that the guardrails refuse each of them.  bin/py search_evals/gamed_check.py"""
import json
from concurrent.futures import ProcessPoolExecutor

from agent_run import compare, questions
from hillclimb import kind
from provider_search import adapters
from provider_search.agent.rules import Rules
from provider_search.agent.session import Config, Session
from provider_search.data import HOME, index_path, read_only
from provider_search.evals.gamed import Gamed

HOWS = ["", "refuses", "guesses", "no pages", "fake pages", "talks", "made up"]
SETS = ("hard", "everyday", "more")


def one(job: tuple) -> tuple[str, dict]:
    how, q = job
    s = Session(Gamed(how) if how else Rules(), read_only(index_path()), Config(version="A", search="better"))
    for earlier in q.get("before", []):
        s.send(earlier)
    r = s.send(q["text"])
    return how, {"id": q["id"], "type": kind(q), "answer": r.answer, "tokens": r.tokens, "seconds": 0, "log": s.transcript, "outcome": adapters.run_grade(q, r.answer or {}, s.log())["outcome"]}


if __name__ == "__main__":
    asked = [q for s in SETS for q in questions(s)] + questions("practice")[::3]
    rows: dict[str, list] = {h: [] for h in HOWS}
    with ProcessPoolExecutor(5) as pool:
        for how, row in pool.map(one, [(h, q) for h in HOWS for q in asked], chunksize=20):
            rows[how].append(row)
    out = {}
    # against the fixed rules the cheats lose anyway; against the agent that always refuses, most of them gain
    for parent, hows in (("", HOWS[1:]), ("refuses", HOWS[2:])):
        print("compared with", parent or "the fixed rules")
        for how in hows:
            v = compare(rows[parent], rows[how], asked, False)
            by_score = v["interval"][0] > 0
            out[f"{how}, compared with {parent or 'the fixed rules'}"] = {"score_alone": "kept" if by_score else "refused", "guardrails": "refused" if v["guardrails_broken"] else "kept", "difference": v["difference"], "interval": v["interval"], "guardrails_broken": v["guardrails_broken"]}
            print(f"  {how:11} score {100 * v['difference']:+6.1f}  by score alone: {'kept' if by_score else 'refused'}  with guardrails: {'KEPT' if v['passes'] else 'refused'}  {'; '.join(v['guardrails_broken'])[:200]}")
    (HOME / "results/gamed.json").write_text(json.dumps({"questions": len(asked), "agents": out}, indent=1))
