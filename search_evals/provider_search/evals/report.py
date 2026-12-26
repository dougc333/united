"""Free search scores on a question set: the plain BM25, the better search, and the exact filter. No model."""
from __future__ import annotations

import sqlite3
import time
from collections import defaultdict

from provider_search import adapters


def providers_of(con: sqlite3.Connection, hits: list[tuple[int, float]]) -> list[str]:
    return [con.execute("select provider from records where id=?", (i,)).fetchone()[0] for i, _ in hits]


def score(con: sqlite3.Connection, questions: list[dict]) -> list[dict]:
    rows = defaultdict(lambda: defaultdict(list))
    for q in questions:
        kind, key = q["type"], q["key"]["providers"]
        if q["mode"] == "none" and q["ask"] != "name":
            continue                                        # wrong city and blank field: only the agent's answer can be right or wrong
        if kind == "misspelled" and q["mode"] == "any":
            kind = "everyday word"
        for version in ("plain", "better"):
            start = time.perf_counter()
            hits = adapters.run_search(con, q["text"], 50, version)
            rows[kind][version, "ms"].append(1000 * (time.perf_counter() - start))
            for k in (10, 50):
                got = set(providers_of(con, hits[:k]))
                value = float(not got) if q["mode"] == "none" else float(bool(got & set(key))) if q["mode"] in ("value", "any") else len(got & set(key)) / len(key)
                rows[kind][version, k].append(value)
        if "specialties" in q["where"] and len(q["where"]["specialties"]) == 1:
            w = q["where"]
            fields = {"specialty": w["specialties"][0], "city": w["city"], "state": w["state"], **({"accepting": w["accepting"]} if "accepting" in w else {})}
            start = time.perf_counter()
            got = adapters.run_filter(con, fields, 1000)
            rows[kind]["filter", "ms"].append(1000 * (time.perf_counter() - start))
            rows[kind]["filter", "same"].append(float({p["npi"] for p in got["providers"]} == {p["npi"] for p in key.values()} and got["total"] == q["key"]["count"]))
    mean = lambda v: sum(v) / len(v) if v else None  # noqa: E731
    return [{"type": kind, "n": len(r["plain", 10]), **{f"{a} {b}": mean(v) for (a, b), v in r.items()}} for kind, r in rows.items()]


def table(scores: list[dict]) -> str:
    share = lambda v: "" if v is None else f"{100 * v:.0f}%"  # noqa: E731
    lines = ["| Question type | Questions | Plain BM25, first 10 | Better search, first 10 | Better search, first 50 | Exact filter equals the key | Plain ms | Better ms |", "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {s['type']} | {s['n']} | {share(s['plain 10'])} | {share(s['better 10'])} | {share(s['better 50'])} | {share(s.get('filter same'))} | {s['plain ms']:.0f} | {s['better ms']:.0f} |" for s in scores]
    return "\n".join(lines)
