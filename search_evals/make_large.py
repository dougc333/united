"""Writes questions/large.json: thousands of generated practice questions, half in states for tuning, half in states that are only for checking.   bin/py search_evals/make_large.py [per kind and side]"""
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from provider_search.data import HOME, index_path, read_only
from provider_search.evals.large import KINDS, SIDE, make_large


def one(job: tuple) -> list[dict]:
    return make_large(read_only(index_path()), *job)


if __name__ == "__main__":
    size = int(sys.argv[1]) if len(sys.argv) > 1 else 250
    with ProcessPoolExecutor(5) as pool:
        qs = [q for part in pool.map(one, [(k, s, size) for k in KINDS for s in ("tune", "check")]) for q in part]
    (HOME / "questions/large.json").write_text(json.dumps({"data": index_path().stem, "sides": SIDE, "questions": qs}, ensure_ascii=False, indent=0))
    print(len(qs), Counter(q["set"] for q in qs), Counter(q["state"] for q in qs).most_common(6), "different openings", len({" ".join(q["text"].lower().split()[:3]) for q in qs}))
