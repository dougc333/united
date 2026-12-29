"""How many dev and test pages are possible when whole families move out of train. Changes nothing.   /Users/dc/geha/.venv/bin/python grow.py"""
import collections as C, csv, json, random, re
from concurrent.futures import ThreadPoolExecutor
O = "/Users/dc/plan_united/out_batch2/"; GIANTS = {"bd70eb3f", "b97fb640", "70651088"}  # split by document: they also hold the "known" pages, so they stay in train
how = lambda x: [t.get("how") or "" for t in json.load(open(f"{O}{x['document']}/page-{x['page']:03d}/blocks.json")) if t["type"] == "table"]
E = {(r["document"], int(re.sub(r"\D", "", r[k]))) for r in csv.DictReader(open("/Users/dc/plan_united/harness/runs/spec-check/findings.csv", encoding="utf-8-sig")) for k in ("page", "wrong_page") if r.get(k) and re.search(r"\d", r[k])}
rows = [json.loads(l) for l in open("pages.jsonl")]; code = [x for x in rows if x["status"] == "passed by code" and x["tables"]]
with ThreadPoolExecutor(8) as pool: h = list(pool.map(how, code))
fam = C.defaultdict(set)
for x, t in zip(code, h):
    if t and all("agrees with docling" in q for q in t) and (x["document"], x["page"]) not in E: fam[x["side"], x["family"]].add(x["words_key"] or (x["document"], x["page"]))
seen = {json.loads(l)["family"] for l in open("pages.jsonl") if False}
move = {f: len(v) for (s, f), v in fam.items() if s == "train" and f not in GIANTS}; stay = {f: len(v) for (s, f), v in fam.items() if s == "train" and f in GIANTS}
print("stay in train:", stay, "| can move:", sum(move.values()), "pages,", len(move), "families, largest", sorted(move.values(), reverse=True)[:8])
for cap in (25, 40, 60):
    size = {s: [min(cap, len(v)) for (t, f), v in fam.items() if t == s] for s in ("dev", "test")}; print("cap", cap, "now", {s: (sum(v), len(v)) for s, v in size.items()}, "with the move, both together:", sum(map(sum, size.values())) + sum(min(cap, n) for n in move.values()), "pages,", sum(map(len, size.values())) + len(move), "families")
for n in (88, 158, 300, 400):
    print(n, "pages: smallest gain seen 4 times out of 5:", ", ".join(f"{100 * 2.49 * (d / n) ** .5:.0f} points when {d:.0%} of pages flip" for d in (.15, .08)))
