import os, sys, json, glob, collections
sys.path.insert(0, "../src")
import policy_rules as P
show = sys.argv[1:]
for f in sorted(glob.glob(os.environ.get("D","policy_test")+"/*.json")):
    if show and not any(s in f for s in show): continue
    d = json.load(open(f)); m = P.Machine(d["rel_path"], d["pages"], d["bad"]).run()
    t = [r for r in m.rules if r["row"]]
    print(f"\n## {f[12:-5][:60]} | {m.plan} | {m.year} | table rules {len(t)}, text rules {len(m.rules)-len(t)}, no benefit {sum(not r['benefit'] and r['kind'] not in ('footnote',) and not r.get('scope') and not r.get('open') for r in t)}, unread tables {len(m.unread)}, missing {P.missing(m, d['rel_path'])}, bad pages {list(d['bad'])}", dict(collections.Counter(r['kind'] for r in t)))
    for u in m.unread[:3]: print("   UNREAD", u["page"], u["block"], u["words"][:12])
    if show and any(s in f for s in show):
        for r in t: print(f"  p{r['page']} r{r['row']} [{r['section'][:30]}] {r['benefit'][:50]} > {r['service'][:45]} | {r['tier'][:28]} {r['setting']} | {r['kind']}: {r['wording'][:60]} {r['values'] or ''} {r.get('answers','')} {[c['wording'][:40] for c in r.get('conditions',[])]} {[x[:40] for x in r.get('footnotes',[])]}")
