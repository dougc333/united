"""The rules of the hill climbing loop: what may be compared, and when a change is kept."""
from __future__ import annotations

import random

ROUNDS = 5000


class Refused(ValueError):
    pass


def changed(old: dict, new: dict) -> list[str]:
    return [k for k in new if new[k] != old.get(k)]


def comparable(parent: dict, now: dict) -> None:
    """Data and questions must be the ones of the parent run. The code is checked by measuring the parent again."""
    for what in ("data", "questions_hash", "grader", "limits"):
        if parent.get(what) != now.get(what):
            raise Refused(f"{what} changed since run {parent['run']}. Nothing else may change with it: record a new baseline first.")


def interval(differences: list[float], seed: int = 1) -> tuple[float, float]:
    """Where the mean difference lies in 95 of 100 draws of the same number of questions."""
    rng, n = random.Random(seed), len(differences)
    if not any(differences):
        return 0.0, 0.0
    means = sorted(sum(rng.choices(differences, k=n)) / n for _ in range(ROUNDS))
    return round(means[int(ROUNDS * 0.025)], 4), round(means[int(ROUNDS * 0.975)], 4)


def judge(old: dict[str, float], new: dict[str, float], kinds: dict[str, str], guardrails: list[str] = ()) -> dict:
    """old and new: question -> score. Kept only if the whole gain is above the noise, no question type is clearly worse and no guardrail is broken."""
    if old.keys() != new.keys():
        raise Refused("the two runs didn't answer the same questions")
    d = {q: new[q] - old[q] for q in old}
    low, high = interval(list(d.values()))
    worse = []
    for kind in sorted(set(kinds[q] for q in d)):
        if interval([x for q, x in d.items() if kinds[q] == kind])[1] < 0:
            worse.append(kind)
    keep = low > 0 and not worse and not guardrails
    why = ("clearly worse: " + ", ".join(worse) + ". ") if worse else ""
    why += "the gain is above the noise" if low > 0 else "the loss is above the noise" if high < 0 else "no difference" if not any(d.values()) else "the difference is within the noise"
    if guardrails:
        why = "guardrail broken: " + "; ".join(guardrails) + ". " + why
    return {"guardrails_broken": list(guardrails), "difference": round(sum(d.values()) / len(d), 4), "interval": [low, high], "gained": sorted(q for q, x in d.items() if x > 0), "lost": sorted(q for q, x in d.items() if x < 0), "worse_types": worse, "passes": keep, "why": why}
