"""Writes question sets.  bin/py search_evals/make_sets.py hard | everyday | more | held

hard, everyday, more   practice (more: distances and companies), in questions/
held                   the held-out set, in held_out/, which git ignores. It is made once, checked, and locked: its hash goes into the ledger. No question is printed."""
import gzip
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from provider_search.data import HOME, index_path, read_only

HELD = HOME / "held_out/questions.json.gz"


def one_kind(job: tuple) -> list[dict]:
    from provider_search.evals.hard import make_hard
    from provider_search.evals import hard
    kind, n, side, avoid = job
    return make_hard(read_only(index_path()), seed=11 if side == "practice" else hard.HELD["seed"], counts={kind: n}, side=side, avoid=avoid)


def places_in_practice() -> frozenset:
    """(state, city) of every practice question, from its search fields and from the offices in its key."""
    con, out = read_only(index_path()), set()
    for name in ("questions", "hard", "everyday", "more"):
        for q in json.loads((HOME / f"questions/{name}.json").read_text())["questions"]:
            if q["set"] in ("test", "held out"):
                continue
            if "city" in q["where"]:
                out.add((q["where"]["state"], q["where"]["city"]))
            if q["mode"] != "count" and "near" not in q["where"]:
                for npi in [p["npi"] for p in q["key"]["providers"].values() if p["npi"]][:20]:
                    out |= {tuple(r) for r in con.execute("select distinct state, city_key from records where npi=?", (npi,))}
    return frozenset(out)


if __name__ == "__main__":
    from provider_search.evals import hard
    which = sys.argv[1]
    if which == "everyday":
        from provider_search.evals.everyday_set import hospital, make_everyday_set
        questions = make_everyday_set(read_only(index_path()), hospital("Duke Regional Hospital", "NC"))
    else:
        counts, side = {"hard": (hard.COUNTS, "practice"), "more": (hard.MORE_COUNTS, "practice"), **({"held": (hard.HELD["counts"], "test")} if hard.RECIPE.exists() else {})}[which]
        if which == "held" and HELD.exists():
            sys.exit("The held-out set exists. It is made only once.")
        avoid = places_in_practice() if which == "held" else frozenset()
        with ProcessPoolExecutor(5) as pool:
            questions = [q for qs in pool.map(one_kind, [(k, n, side, avoid) for k, n in counts.items()]) for q in qs]
    text = json.dumps({"data": index_path().stem, "questions": questions}, indent=1, ensure_ascii=False)
    if which == "held":
        HELD.parent.mkdir(exist_ok=True)
        HELD.write_bytes(gzip.compress(text.encode(), mtime=0))
        print("hash", hashlib.sha256(HELD.read_bytes()).hexdigest())
    else:
        (HOME / f"questions/{which}.json").write_text(text)
    print(which, len(questions), dict(Counter(q["type"] for q in questions)))
