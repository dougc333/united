"""The queries that Opus really typed into the search, saved from its two passes, given to other search versions. No model runs.   bin/py search_evals/replay.py

Right: a provider of the question's answer key is in the first 10. Questions without a provider in the key are left out."""
import json
import random
from collections import defaultdict

from provider_search import adapters
from provider_search.data import HOME, index_path, read_only
from provider_search.evals.report import providers_of
from provider_search.pipelines.search import Settings

KEPT = {"drop_filler": True, "numbers_decide": True}
OLD = KEPT | {"drop_phrases": True, "near_spellings": 60, "every_word_first": True}
VERSIONS = {"plain BM25": {}, "kept: numbers and filler words": KEPT, "old, as in the second pass (words in the index)": OLD | {"index_text": "words and persons"}, "old, with the word list": OLD | {"everyday_list": True},
            "kept + every word first": KEPT | {"every_word_first": True}, "kept + spelling": KEPT | {"near_spellings": 60}, "kept + spelling of unknown words": KEPT | {"fix_unknown": 60}, "kept + state names": KEPT | {"state_names": True}, "kept + word list": KEPT | {"everyday_list": True}}


def queries() -> list[tuple[str, str, frozenset]]:
    """(question, query, right providers), each query once for a question."""
    con, keys = read_only(index_path()), {}
    for name in ("hard", "everyday", "more"):
        for q in json.loads((HOME / f"questions/{name}.json").read_text())["questions"]:
            npis = [p["npi"] for p in q["key"]["providers"].values()] or q["key"].get("allowed") or []
            keys[q["id"]] = frozenset(r[0] for n in npis if n for r in con.execute("select distinct provider from records where npi=?", (n,)))
    out = []
    for f in ("opus-first-regraded-4", "opus-second-regraded-2"):
        for r in map(json.loads, (HOME / f"results/agent/{f}.jsonl").read_text().splitlines()):
            out += [(r["id"], e["call"]["args"]["text"], keys.get(r["id"], frozenset())) for e in r["log"] if e.get("call") and e["call"]["name"] == "search_providers"]
    return list(dict.fromkeys(out))


if __name__ == "__main__":
    every, con = queries(), read_only(index_path())
    asked = [q for q in every if q[2]]
    hits = {v: [float(bool(set(providers_of(con, adapters.run_search(con, text, 10, Settings.of(s).dict()))) & right)) for _, text, right in asked] for v, s in VERSIONS.items()}
    by = defaultdict(list)
    for i, (qid, _, _) in enumerate(asked):
        by[qid].append(i)
    rng, base, told = random.Random(1), hits["kept: numbers and filler words"], {}
    for v, h in hits.items():
        d = [(sum(h[i] - base[i] for i in g), len(g)) for g in by.values()]                 # whole questions are drawn, as their queries belong together
        draws = sorted(sum(a for a, _ in x) / sum(n for _, n in x) for x in (rng.choices(d, k=len(d)) for _ in range(2000)))
        told[v] = {"right": int(sum(h)), "of": len(h), "against kept": [round(sum(h) / len(h) - sum(base) / len(h), 3), round(draws[50], 3), round(draws[1949], 3)],
                   "gained": [asked[i][1] for i in range(len(h)) if h[i] > base[i]], "lost": [asked[i][1] for i in range(len(h)) if h[i] < base[i]]}
    (HOME / "results/replay.json").write_text(json.dumps({"data": index_path().stem, "queries": len(every), "with a right provider": len(asked), "questions": len(by), "versions": told}, indent=1))
    print(len(every), "queries,", len(asked), "with a right provider, from", len(by), "questions")
    for v, t in told.items():
        print(f"{v:50} {t['right']}/{t['of']}  {t['against kept']}  gained {t['gained'][:4]} lost {t['lost'][:4]}")
