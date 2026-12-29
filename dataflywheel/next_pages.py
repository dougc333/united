"""Order for the pages not read yet: only those of which at most half of Docling's rows stand on a safe page already, or on an earlier page of this list. -> corpus/next.jsonl"""
import collections as C, json, random
from pathlib import Path
import corpus_count as cc
if __name__ == "__main__":
    H = cc.HERE / "corpus"; rows = {(a, b): r for a, b, r in map(json.loads, open(H / "rows.jsonl"))}; got = [json.loads(l) for l in open(H / "read.jsonl")]; done = {(x["rel"], x["page"]) for x in got}
    seen = {q for x in cc.placed(cc.rest()) for q in rows[x["rel"], x["page"]]}; pool = [x for l in open(H / "pool.jsonl") if ((x := json.loads(l))["rel"], x["page"]) not in done]; random.Random(7).shuffle(pool)
    k = [x["kind"] for x in got]; ok = C.Counter(x["family"] for x in cc.rest()); tried = C.Counter(x["family"] for x in got); out = []
    for x in sorted(pool, key=lambda x: -(ok[x["family"]] + 1) / (tried[x["family"]] + 6)):  # families that read well come first
        r = rows[x["rel"], x["page"]]
        if r and sum(q in seen for q in r) <= .5 * len(r): seen |= set(r); out.append(x)
    (H / "next.jsonl").write_text("".join(json.dumps(x) + "\n" for x in out)); print(len(pool), "unread,", len(out), "with mostly new rows")
