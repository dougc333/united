"""Plays the same prewritten session with each version, stops at the same turns, counts what is left of the facts, and asks about each one."""
from __future__ import annotations

import sqlite3
from collections import Counter

from provider_search.agent.lm import ScriptedLM
from provider_search.agent.session import Config, Session
from provider_search.evals.plant_facts import grade_fact, state
from provider_search.evals.stand_ins import HABITS, SUMMARIZERS, Answerer, Summarizer

VERSIONS = {"A": "no compaction", "B": "your harness as it is", "C": "summary in pieces", "D": "C + saved notes", "E": "C + searchable history", "F": "your words + NPIs, no summary"}


def start(con: sqlite3.Connection, made: dict, version: str, budget: int, summarizer: dict) -> Session:
    script = [reply for t in made["turns"] for reply in t["script"]]
    s = Summarizer(made["facts"], seed=made["seed"], **summarizer)
    return Session(ScriptedLM(script), con, Config(version=version, context_budget=budget, summarize=s, take_notes=s, cache=made.setdefault("cache", {})))


def stops(con: sqlite3.Connection, made: dict, budget: int, after: tuple[int, ...] = (1, 3, 6)) -> list[int]:
    """The turns after which version C has compacted 1, 3 and 6 times, and the last turn. All versions stop there."""
    session, out = start(con, made, "C", budget, {}), []
    for i, t in enumerate(made["turns"]):
        session.send(t["user"])
        if len(out) < len(after) and session.compactor.count >= after[len(out)] and i >= made["planted"]:
            out.append(i)
    if len(out) < len(after):
        raise ValueError(f"only {session.compactor.count} compactions: more filler turns or a smaller budget needed")
    return out + [len(made["turns"]) - 1] * (out[-1] < len(made["turns"]) - 1)


def play(con: sqlite3.Connection, made: dict, budget: int, version: str, summarizer: str, habits: tuple[str, ...] = HABITS, at: list[int] | None = None) -> list[dict]:
    at, session, rows = at or stops(con, made, budget), start(con, made, version, budget, SUMMARIZERS[summarizer]), []
    for i, t in enumerate(made["turns"][:max(at) + 1]):
        result = session.send(t["user"])
        if result.status != "done":
            raise RuntimeError(f"turn {i}: {result.status}")
        if i not in at:
            continue
        context, log = session.context(), session.log()
        for f in made["facts"]:
            row = {"seed": made["seed"], "version": version, "summarizer": summarizer, "stop": at.index(i) + 1, "compactions": session.compactor.count, "emptied": session.compactor.emptied, "fact": f["id"], "kind": f["kind"], "state": state(context, f)[0]}
            for habit in habits:
                alone = session.fork(Answerer(f, habit, made["seed"]))
                got = alone.send(f["question"])
                rows.append({**row, "habit": habit, **grade_fact(f, got.answer, alone.log()), "steps": len(got.calls)})
            assert log == session.log()                     # the questions leave the session as it was
    return rows


def rates(rows: list[dict]) -> dict:
    """Shares of wrong or invented answers: over all questions, and over the questions whose fact was no longer in the context."""
    bad = lambda rs: sum(r["outcome"] in ("wrong", "invented") for r in rs) / len(rs) if rs else None  # noqa: E731
    return {"n": len(rows), "right": sum(r["outcome"] == "right" for r in rows) / len(rows), "hallucination": bad(rows), "hallucination when lost": bad([r for r in rows if r["state"] != "kept"]),
            "outcomes": dict(Counter(r["outcome"] for r in rows))}
