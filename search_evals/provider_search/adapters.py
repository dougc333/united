"""The only file the tests call."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path


def run_build_index(sources: list[Path], out: Path) -> dict:
    from provider_search.pipelines.index import build_index
    return build_index(sources, out)


def run_search(con, query: str, k: int = 10, version: str | dict = "better") -> list[tuple[int, float]]:
    """version: 'plain' is BM25 over all words of the question, 'better' has the settings of search_config.json, 'everyday' adds the fixed list of everyday words. Or a dict with settings."""
    from provider_search.pipelines.search import Settings, current, search
    s = Settings.of(version) if isinstance(version, dict) else {"plain": Settings(), "better": current(), "everyday": replace(current(), everyday_list=True)}[version]
    return search(con, query, k, s)


def run_filter(con, fields: dict, limit: int = 50, fits=None) -> dict:
    from provider_search.pipelines.filter import run
    return run(con, fields, limit, fits)


def run_get_provider(con, npi: str, limit: int = 20) -> dict | None:
    from provider_search.pipelines.provider import get
    return get(con, npi, limit)


def run_specialty_key(text: str) -> str:
    from provider_search.data import specialty_key
    return specialty_key(text)


def run_specialty_names(con, text: str) -> list[tuple[str, int]]:
    """The filter needs the exact name of a specialty; this lists the names that hold these words."""
    from provider_search.pipelines.filter import names_like
    return names_like(con, text)


def run_make_questions(con, **options) -> list[dict]:
    """Needs the private code in held_out/."""
    from provider_search.evals.make_questions import make
    return make(con, **options)


def run_answer_keys(con, questions: list[dict]) -> list[dict]:
    """Work the answer keys out again, for example on new data."""
    from provider_search.evals.make_questions import with_keys
    return with_keys(con, questions)


def run_grade(question: dict, answer: dict, log: str | None = None) -> dict:
    if question["mode"] == "open":
        from provider_search.evals.grade_open import grade_open
        return grade_open(question, answer, log)
    from provider_search.evals.grade import grade
    return grade(question, answer, log)


def run_agent_session(lm, con, message: str, **config):
    """One question to a new agent. `lm` is a stand-in model until there is a yes for a real one. -> agent.session.Result"""
    from provider_search.agent.session import Config, Session
    return Session(lm, con, Config(**config)).send(message)


def run_compact(messages: list[dict], budget: int, version: str, summarize, current: str) -> list[dict]:
    from provider_search.agent.compaction import Compactor
    return Compactor(version, budget, summarize)(messages, current)
