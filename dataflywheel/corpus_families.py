"""Families over batch 2 and the rest of the corpus together, by the rule of families.py. A family with any dev, test or "known" page can't be trained on. No model.
-> corpus/pool.jsonl: the distinct English table pages that may be read for training, one line each, with family, kind and layout group"""
import collections as C, json, re
from pathlib import Path
from families import name
HERE = Path(__file__).resolve().parent
new = {(x := json.loads(l))["rel"]: x["pages"] for l in open(HERE / "corpus/keys.jsonl")}; tab = {(x := json.loads(l))["rel"]: set(x["pages"]) for l in open(HERE / "corpus/list.jsonl")}
keys = json.loads((HERE / ".page_keys.json").read_text()) | {r: [p[1] for p in v] for r, v in new.items()}
rows = [json.loads(l) for l in open(HERE / "pages.jsonl")]; e2 = json.loads((HERE / "exp2.json").read_text()); ev = {x[3] for s in ("dev_exact", "test_exact", "dev_hard") for x in e2[s]}
closed = {x["rel_path"] for x in rows if x["family"] in ev or x["side"] in ("dev", "test", "known")}  # documents that are held out
parent = {r: r for r in keys}
def root(x):
    while parent[x] != x: parent[x] = x = parent[parent[x]]
    return x
names, where = C.defaultdict(list), C.defaultdict(set)
for r in keys:
    if n := name(r): names[n].append(r)
    for k in keys[r]:
        if k: where[k].add(r)
for g in names.values():
    for r in g[1:]: parent[root(r)] = root(g[0])
shared = C.Counter()
for g in where.values():
    if 1 < len(g) <= 30:
        g = sorted(g)
        for i, a in enumerate(g):
            for b in g[i + 1:]: shared[a, b] += 1
for (a, b), n in shared.items():
    if n >= 2 and n >= .2 * min(len(keys[a]), len(keys[b])): parent[root(a)] = root(b)
out_words = {k for r in closed for k in keys.get(r, []) if k}
giants = {r for r in keys if False}
bad_roots = {root(r) for r in closed if r in parent}
kind = lambda r: "drug list" if re.search(r"pdl|drug.?list|formular|preferred-drug|preventive-med|ppaca", r, re.I) else "provider directory" if re.search(r"director", r, re.I) else "handbook" if re.search("handbook|manual", r, re.I) else "other"
why, seen, pool = C.Counter(), set(), []
for r in sorted(new):
    f = root(r)
    for n, k, words, en, es in new[r]:
        if n not in tab[r]: continue
        q = "table pages" if True else ""; why[q] += 1
        if f in bad_roots: why["related to a held-out document"] += 1; continue
        if es >= en or en < 3 and words > 60: why["not English"] += 1; continue
        if not k: why["under 25 words"] += 1; continue
        if k in out_words: why["same words as a held-out page"] += 1; continue
        if k in seen: why["same words as another page, numbers aside"] += 1; continue
        seen.add(k); pool.append({"rel": r, "page": n, "family": f, "kind": kind(r), "key": k})
(HERE / "corpus/pool.jsonl").write_text("".join(json.dumps(x) + "\n" for x in pool))
print(dict(why), "| left", len(pool)); fam = C.defaultdict(C.Counter)
for x in pool: fam[x["kind"]][x["family"]] += 1
for k, v in fam.items(): print(k, sum(v.values()), "pages", len(v), "families, largest", [(n, f.split("/")[-1][:40]) for f, n in v.most_common(6)], {c: sum(min(c, n) for n in v.values()) for c in (50, 100, 200, 400)})
print("held-out roots", len(bad_roots), "new docs tied to them", sum(root(r) in bad_roots for r in new), C.Counter(kind(r) for r in new if root(r) in bad_roots))
g = C.Counter(root(r) for r in new); print("documents per family", [(n, f.split('/')[-1][:40], f in bad_roots) for f, n in g.most_common(6)])
