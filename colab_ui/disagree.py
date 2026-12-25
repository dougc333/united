"""Do pages where the readers disagree have more errors? Uses no model.   /Users/dc/geha/.venv/bin/python disagree.py test"""
import json, math, sys
from pathlib import Path
H = Path(__file__).resolve().parent; name = sys.argv[1]; L = lambda f: json.loads((H / f).read_text())
P = L(f"records/{name}/index.json")["pages"]; J = L(f"judge/{name}.json"); R = L(f"reviews/{name}.json"); S = L(f"claude/{name}/summary.json")
def fisher(a, b, c, d):
    n, r, k = a + b + c + d, a + b, a + c; C = math.comb; p = lambda x: C(r, x) * C(n - r, k - x) / C(n, k); p0 = p(a)
    return sum(p(x) for x in range(max(0, k - (n - r)), min(r, k) + 1) if p(x) <= p0 * (1 + 1e-9))
def auc(pos, neg): return sum((x > y) + .5 * (x == y) for x in pos for y in neg) / max(1, len(pos) * len(neg))
rows = []
for p in P:
    if p["key"] not in J or "colab" not in p["blocks"] or "docling" not in p["blocks"]: continue
    I = [i for i in J[p["key"]]["issues"] if i["check"] != "false"]; m = R.get(p["key"], {}); no = {k for k, v in m.get("marks", {}).items() if v == "wrong" and k not in m.get("switched", [])}
    I = [i for i in I if i["id"] not in no]
    d = {}
    for c in ("colab-docling", "opus-colab", "opus-docling"):
        a, b = c.split("-"); q = p["compare"].get(c)
        if not q: continue
        n = p["blocks"][a] + p["blocks"][b]; sh = lambda r: [t[:2] for t in p["tables"].get(r, [])]
        d[c] = {"box overlap": 1 - q["overlap_sum"] / q["boxes"] if q["boxes"] else 1, "unmatched blocks": 1 - 2 * q["partners"] / n if n else 0, "block type": 1 - q["same_type"] / q["partners"] if q["partners"] else 1,
                "order": 1 - q["order_same"] / q["order_pairs"] if q["order_pairs"] else 0, "table shape": float(sh(a) != sh(b))}
    f = p["box_from"]["colab"]; model = f.get("found by the Colab model", 0); draft = f.get("first draft, kept", 0); tot = sum(f.values())
    rows.append({"key": p["key"], "out": p["left_out"], "ser": sum(bool(i.get("serious")) for i in I), "small": sum(not i.get("serious") for i in I), "d": d, "kind": "model" if model else "draft only" if draft == tot else "changed or Docling", "first": S.get(p["key"], {}).get("first", 0)})
use = [r for r in rows if not r["out"]]
def line(t, g): n = len(g); print(f"  {t:34} {n:4} pages  serious on {sum(r['ser'] > 0 for r in g):3} ({sum(r['ser'] > 0 for r in g) / max(1, n):4.0%})  serious/page {sum(r['ser'] for r in g) / max(1, n):.2f}  small/page {sum(r['small'] for r in g) / max(1, n):.2f}")
def table(c, G, T):
    print(f"\n== {c}: {len(G)} pages")
    for k, t in T.items():
        a = [r for r in G if r["d"][c][k] > t]; b = [r for r in G if r["d"][c][k] <= t]; x, y = sum(r["ser"] > 0 for r in a), sum(r["ser"] > 0 for r in b)
        print(f"{k} (differs = more than {t:.0%})  p={fisher(x, len(a) - x, y, len(b) - y):.4f}  ranking {auc([r['d'][c][k] for r in G if r['ser']], [r['d'][c][k] for r in G if not r['ser']]):.2f}"); line("differs", a); line("agrees", b)
T = {"box overlap": .2, "unmatched blocks": .1, "block type": .05, "order": .05, "table shape": 0}
print("all", len(rows)); line("counted", use); line("left out by dc", [r for r in rows if r["out"]])
for k in ("draft only", "changed or Docling", "model"): line("Colab boxes: " + k, [r for r in use if r["kind"] == k])
for c in ("colab-docling", "opus-colab"):
    table(c, [r for r in use if c in r["d"]], T); table(c, [r for r in use if c in r["d"] and r["kind"] != "draft only"], T); print("^ without the draft-only pages")
    G = [r for r in use if c in r["d"]]; bad = sum(r["ser"] > 0 for r in G); print("any of n signs:")
    for n in range(1, 6):
        fl = [r for r in G if sum(r["d"][c][k] > t for k, t in T.items()) >= n]; x = sum(r["ser"] > 0 for r in fl); print(f"  at least {n}: flags {len(fl)}, catches {x} of {bad}, good pages flagged {len(fl) - x} of {len(G) - bad}")
print("Opus first try serious:", [(r["key"][:30], {c: {k: round(v, 2) for k, v in x.items()} for c, x in r["d"].items() if "opus" in c}) for r in rows if r["first"]])
