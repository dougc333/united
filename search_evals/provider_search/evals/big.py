"""Scores a search version on questions/large.json and decides what stays. Every batch is stored, so nothing is measured twice.

Each question is measured in two forms: the sentence as asked, and the keywords that an agent types into the search.
The rule: a part stays only if the search is better with it, above the noise, on the states for tuning AND on the states that are only for checking, in at least one form,
and nothing gets clearly worse in any form or group of states: not the total, and no kind of question by more than a point."""
from __future__ import annotations

import hashlib
import json
import os
import random
from collections import defaultdict
from functools import lru_cache

from provider_search import adapters
from provider_search.data import HOME, RUNS, index_path, read_only
from provider_search.evals.report import providers_of

FILE, STORE = HOME / "questions/large.json", RUNS / "large"
SIDES, FORMS = ("tune", "check"), ("asked", "keywords")
CODE = ("pipelines/search.py", "pipelines/everyday.py", "data.py", "evals/report.py", "adapters.py")
HOW = b"found in the first 10; lists by share; unknown numbers must give nothing"        # change it with `value`
ROUNDS = 2000


def sha(*parts: bytes) -> str:
    return hashlib.sha256(b"\0".join(parts)).hexdigest()[:12]


@lru_cache(maxsize=1)
def batches() -> dict[str, list[dict]]:
    """'asked, tune: name' -> its questions, with the text of that form"""
    f = json.loads(FILE.read_text())
    if f["data"] != index_path().stem:
        raise RuntimeError("the large set belongs to other data: make_large.py")
    out = defaultdict(list)
    for q in f["questions"]:
        for form in FORMS:
            out[f"{form}, {q['set']}: {q['type']}"].append(q | {"text": q["text"] if form == "asked" else q["keywords"]})
    return dict(out)


def code() -> str:
    return sha(*((HOME / "provider_search" / f).read_bytes() for f in CODE))


def stored(settings: dict, batch: str):
    key = sha(json.dumps(settings, sort_keys=True).encode(), json.dumps(batches()[batch], sort_keys=True).encode(), index_path().stem.encode(), code().encode(), HOW)
    return STORE / f"{key}.json"


def value(con, q: dict, settings: dict) -> float:
    """Found in the first 10 results: 1 or 0; for a short list the share of it."""
    got, right = set(providers_of(con, adapters.run_search(con, q["text"], 10, settings))), set(q["right"])
    return float(not got) if q["mode"] == "none" else len(got & right) / len(right) if q["mode"] == "set" else float(bool(got & right))


def measure(settings: dict, batch: str, beat=lambda *_: None) -> dict:
    out = stored(settings, batch)
    if not out.exists():
        con, scores = read_only(index_path()), {}
        for q in batches()[batch]:
            scores[q["id"]] = round(value(con, q, settings), 3)
            beat(len(scores))
        con.close()
        STORE.mkdir(parents=True, exist_ok=True)
        part = out.with_suffix(f".{os.getpid()}.part")
        part.write_text(json.dumps(scores))
        os.replace(part, out)
    return {"batch": batch, "n": len(batches()[batch])}


def scores(settings: dict) -> dict[str, dict[str, float]]:
    return {form: {k: v for b in batches() if b.startswith(form) for k, v in json.loads(stored(settings, b).read_text()).items()} for form in FORMS}


def by_state(ids: list[str]) -> list[list[str]]:
    state, out = states(), defaultdict(list)
    for i in ids:
        out[state[i]].append(i)
    return list(out.values())


@lru_cache(maxsize=1)
def states() -> dict[str, str]:
    return {q["id"]: q["state"] for qs in batches().values() for q in qs}


@lru_cache(maxsize=1)
def kinds() -> dict[str, str]:
    return {q["id"]: q["type"] for qs in batches().values() for q in qs}


def ids_of(side: str, kind: str = "") -> list[str]:
    return [q["id"] for b, qs in batches().items() if b.startswith(f"asked, {side}: ") and (not kind or b == f"asked, {side}: {kind}") for q in qs]


def mean(values: dict[str, float], ids: list[str]) -> list[float]:
    """[mean, low, high]. Whole states are drawn again and again, because questions of one state share its layouts: 95 of 100 draws lie in the range."""
    rng, groups = random.Random(1), [(sum(values[i] for i in g), len(g)) for g in by_state(ids)]
    draws = sorted(sum(a for a, _ in d) / sum(n for _, n in d) for d in (rng.choices(groups, k=len(groups)) for _ in range(ROUNDS)))
    return [round(x, 4) for x in (sum(values[i] for i in ids) / len(ids), draws[int(ROUNDS * 0.025)], draws[int(ROUNDS * 0.975)])]


def compare(old: dict, new: dict) -> dict:
    """What the change from the first to the second brings: {form: {side: ...}}, and whether it passes the rule."""
    out: dict = {}
    for form in FORMS:
        d, out[form] = {i: new[form][i] - old[form][i] for i in new[form]}, {}
        for side in SIDES:
            each = {k: mean(d, ids_of(side, k)) for k in sorted(set(kinds().values()))}
            out[form][side] = {"n": len(ids_of(side)), "gain": mean(d, ids_of(side)), "worse": {k: m for k, m in each.items() if m[2] < 0 and m[0] < -0.01}, "kinds": {k: m[0] for k, m in each.items() if abs(m[0]) >= 0.005}}
    better = any(all(out[f][s]["gain"][1] > 0 for s in SIDES) for f in FORMS)
    worse = [f"{f}, {s}: {k}" for f in FORMS for s in SIDES for k in ([*out[f][s]["worse"]] + (["total"] if out[f][s]["gain"][2] < 0 else []))]
    return {**out, "stays": better and not worse, "why": "clearly worse: " + "; ".join(worse) if worse else "better on both groups of states" if better else "no gain above the noise on both groups of states"}


def summary(settings: dict) -> dict:
    v = scores(settings)
    return {f: {s: {"n": len(ids_of(s)), "score": mean(v[f], ids_of(s)), "kinds": {k: mean(v[f], ids_of(s, k))[0] for k in sorted(set(kinds().values()))}} for s in SIDES} for f in FORMS}
