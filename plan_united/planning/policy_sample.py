import sys, json, glob, random
sys.path.insert(0, "../src"); import policy_rules as P
random.seed(int(sys.argv[1])); n = int(sys.argv[2]); A = []
for f in glob.glob("policy_test/*.json"):
    d = json.load(open(f)); m = P.Machine(d["rel_path"], d["pages"], d["bad"]).run()
    T = {(int(p), b["id"]): b for p, bs in d["pages"].items() for b in bs if b["type"] == "table"}
    A += [(f, T[r["page"], r["block"]], r) for r in random.sample([r for r in m.rules if r["row"]], 8)]
for k, (f, t, r) in enumerate(random.sample(A, min(n, len(A)))):
    i = r["row"] - 1
    print(f"\n{k}. {f[12:42]} p{r['page']} r{r['row']}  RULE [{r['section'][:40]}] {r['benefit'][:60]} > {r['service'][:50]} | {r['tier'][:34]} {r['setting']} {r.get('column','')[:20]!r} | {r['kind']}: {r['wording'][:70]} {r.get('answers','')} {len(r.get('conditions',[]))}c {len(r.get('footnotes',[]))}f {r.get('open','')}")
    rows = t["rows"]; up = [x for x in range(max(0, i - 5), i + 1)]
    for x in sorted({0, 1, *up}):
        if x < len(rows): print("     ", x + 1, [c[:34] for c in rows[x]])
