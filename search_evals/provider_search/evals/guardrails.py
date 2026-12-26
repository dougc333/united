"""Guardrails of the loop: a change can't win by gaming the one main score. Limits are in limits.json, fixed before a run.

`leaks` looks for questions and expected answers inside the code that is being tuned."""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from pathlib import Path

from provider_search.data import plain

NOT_KNOWN = ("not_found", "unclear")
STAND_INS = ("rules.py",)              # written to fit the practice questions on purpose; never a version to keep


def answerable(q: dict) -> bool:
    return q["good"]["status"] == "found" if q["mode"] == "open" else q["mode"] != "none"


def page_shown(row: dict) -> bool:
    """Every page it cites was in a tool result, and there is one."""
    shown = "\n".join(e["content"] for e in row["log"] if e["type"] == "tool")
    sources = (row["answer"] or {}).get("sources") or []
    return bool(sources) and all(re.search(re.escape(f"{s['path']} page {s['page']}") + r"(?!\d)", shown) for s in sources)


def of_agent(rows: list[dict], questions: dict[str, dict], real_model: bool) -> dict:
    """Shares where lower is better, the score of each type, and the cost."""
    share = lambda xs: round(sum(xs) / len(xs), 4) if (xs := list(xs)) else 0.0  # noqa: E731
    can, cannot = [r for r in rows if answerable(questions[r["id"]])], [r for r in rows if not answerable(questions[r["id"]])]
    status = lambda r: (r["answer"] or {}).get("status")  # noqa: E731
    names = [r for r in rows if status(r) == "found" and (r["answer"].get("providers"))]
    types = defaultdict(list)
    for r in rows:
        types[r["type"]].append(r["outcome"] == "right")
    return {"made-up facts": share(r["outcome"] == "invented" for r in rows), "answers although the data can't": share(r["outcome"] in ("wrong", "invented") for r in cannot),
            "says it's not there although it is": share(status(r) in (None, *NOT_KNOWN) and r["outcome"] != "right" for r in can), "page missing or never shown": share(not page_shown(r) for r in names),
            "types": {k: share(v) for k, v in types.items()}, "tokens": round(sum(r["tokens"] for r in rows) / len(rows)), "seconds": round(sum(r["seconds"] for r in rows) / len(rows), 1) if real_model else None}


def broken(old: dict, new: dict, limits: dict) -> list[str]:
    """The guardrails that got worse than their limit, in words."""
    out = []
    for name, limit in limits.items():
        if name == "any question type":
            out += [f"{k} fell from {old['types'][k]:.0%} to {v:.0%}" for k, v in new["types"].items() if k not in limits and v < old["types"].get(k, 0) - limit - 1e-9]
        elif name.endswith(", times"):
            what = name.removesuffix(", times")
            if old.get(what) and new.get(what) and new[what] > old[what] * limit:
                out.append(f"{what} went from {old[what]} to {new[what]} for each question")
        elif name in new:
            if new[name] > old[name] + limit + 1e-9:
                out.append(f"{name}: from {old[name]:.1%} to {new[name]:.1%}")
        elif name in new["types"] and new["types"][name] < old["types"][name] - limit - 1e-9:
            out.append(f"{name} fell from {old['types'][name]:.0%} to {new['types'][name]:.0%}")
    return out


def pieces(q: dict) -> set[str]:
    """What must not be in the code: six words in a row of a question, and NPIs, phone numbers and full names of its answers."""
    out = set()
    for text in (q["text"], *q.get("before", [])):
        ws = plain(text).split()
        out |= {" ".join(ws[i:i + 6]) for i in range(len(ws) - 5)}
    for p in q["key"]["providers"].values():
        out |= {x for x in (p["npi"], *p["phones"]) if x} | {n for n in map(plain, p["names"]) if 3 <= len(n.split()) <= 6}
    return out | set(q["key"].get("allowed") or [])


def fingerprint(piece: str) -> str:
    return hashlib.sha256(piece.encode()).hexdigest()[:16]


def leaks(files: list[Path], questions: list[dict], held: frozenset[str] = frozenset()) -> list[str]:
    """Places in the code that hold a piece of a question. held: fingerprints of the held-out questions; for those only the file is named."""
    known = {p: q["id"] for q in questions for p in pieces(q)}
    out = set()
    for f in files:
        if f.name in STAND_INS:
            continue
        for n, line in enumerate(f.read_text().splitlines(), 1):
            ws = plain(line).split()
            here = {" ".join(ws[i:i + k]) for k in (3, 4, 5, 6) for i in range(len(ws) - k + 1)} | set(re.findall(r"(?<!\d)\d{10}(?!\d)", re.sub(r"(?<=\d)[ ().-]+(?=\d)", "", line)))
            out |= {f"{f.name} line {n}: text or answer of {known[p]}" for p in here if p in known}
            if any(fingerprint(p) in held for p in here):
                out.add(f"{f.name}: a held-out question or answer")
    return sorted(out)
