"""Nested training sets for the learning curve of the 9B, from the safe pages of corpus_count.py. No model.   /Users/dc/geha/.venv/bin/python make_sets.py -> curve/sets.json

A page is left out when more than half of its table rows (numbers aside) already stand in pages chosen before it: drug lists repeat each other. The same
for rows that stand in a dev or test page. At most 25 pages of one layout and 300 of one family. The order is random, so a smaller set is a random part of the larger ones: same mix, only fewer pages."""
import collections as C, json, random, re, zipfile
from pathlib import Path
import corpus_count as cc
HERE = Path(__file__).resolve().parent; SAME, LAYOUT, FAMILY = .5, 25, 300
def rows(blocks):
    out = [re.sub(r"[\W\d_]+", "", " ".join(c for c in r if c not in ("<<", "^^"))).lower() for b in blocks if b["type"] == "table" for r in b["rows"]]
    return [r for r in out if len(r) >= 6]


def main():
    held = set()
    with zipfile.ZipFile(HERE / "colab2/last.zip") as z:
        for s in ("dev_exact", "test_exact", "dev_hard"):
            for l in z.read(f"work/{s}.jsonl").decode().splitlines(): p = json.loads(l); held |= set(rows(p.get("answer") or p["draft"]))
    pool = cc.placed(cc.batch2() + cc.rest()); random.Random(20261225).shuffle(pool); why, seen, lay, fam, out = C.Counter(), set(), C.Counter(), C.Counter(), []
    for x in pool:
        r = rows(x["blocks"]); f, g = x["family"], cc.layout(x)
        if not r: why["no words in its tables"] += 1; continue
        if sum(q in held for q in r) > SAME * len(r): why["mostly rows of a dev or test page"] += 1; continue
        if sum(q in seen for q in r) > SAME * len(r): why["mostly rows of chosen pages"] += 1; continue
        if lay[g] >= LAYOUT: why["layout full"] += 1; continue
        if fam[f] >= FAMILY: why["family full"] += 1; continue
        seen |= set(r); lay[g] += 1; fam[f] += 1; out.append(x)
    e = json.loads((HERE / "exp2.json").read_text()); shut = {q for s in ("dev_exact", "test_exact", "dev_hard") for *_, q in e[s]} | set(e["moved_out_of_train"]); assert not shut & {x["family"] for x in out}
    print("safe pages", len(pool), "| left out:", dict(why), "| kept", len(out)); n = len(out); sizes = [n // 4 // 10 * 10, n // 2 // 10 * 10, n]  # a quarter, half, all
    for s in sizes:
        v = out[:s]; print(f"\n{s} pages, {len({x['family'] for x in v})} families, {len({cc.layout(x) for x in v})} layouts")
        for k, c in C.Counter(x["kind"] for x in v).most_common(): w = [x for x in v if x["kind"] == k]; print(f"   {k:32}{c:6} pages {len({x['family'] for x in w}):4} families {len({cc.layout(x) for x in w}):5} layouts")
    (HERE / "curve/sets.json").write_text(json.dumps({"sizes": sizes, "pages": [{k: x[k] for k in ("rel", "page", "family", "kind")} | {"document": x.get("document")} for x in out]}))


if __name__ == "__main__": main()
