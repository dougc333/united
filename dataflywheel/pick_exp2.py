"""Draw the dev and test pages of round 2. No model.   /Users/dc/geha/.venv/bin/python pick_exp2.py -> exp2.json

Whole document families move out of train, never out of dev or test, so no family is on two sides. Families with a page that people or prompts have seen
(the 209 Colab test pages) can only go to dev. The three largest families stay in train: they are split by document and also hold the "known" pages.
At most 40 pages from one family. The hard dev pages stay as in round 1. Only counts are printed.
"""
import collections as C, csv, hashlib, json, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
HERE, O, UNITED = Path(__file__).resolve().parent, Path("/Users/dc/plan_united/out_batch2"), Path(__file__).resolve().parents[1]
GIANTS, CAP, rng = {"bd70eb3f", "b97fb640", "70651088"}, 40, random.Random(20261226)
how = lambda x: [t.get("how") or "" for t in json.loads((O / x["document"] / f"page-{x['page']:03d}/blocks.json").read_text()) if t["type"] == "table"]
with open("/Users/dc/plan_united/harness/runs/spec-check/findings.csv", encoding="utf-8-sig") as f: ERRORS = {(r["document"], int(re.sub(r"\D", "", r[k]))) for r in csv.DictReader(f) for k in ("page", "wrong_page") if r.get(k) and re.search(r"\d", r[k])}
rows = [json.loads(l) for l in open(HERE / "pages.jsonl")]; code = [x for x in rows if x["status"] == "passed by code" and x["tables"]]
with ThreadPoolExecutor(8) as pool: h = list(pool.map(how, code))
sure = C.defaultdict(dict)
for x, t in zip(code, h):
    if t and all("agrees with docling" in q for q in t) and (x["document"], x["page"]) not in ERRORS and x["side"] in ("train", "dev", "test") and x["family"] not in GIANTS: sure[x["side"], x["family"]].setdefault(x["words_key"] or f"{x['document']} {x['page']}", x)
old = json.loads((HERE / "exp1.json").read_text()); before = {s: [tuple(x) for x in old[f"{s}_exact"]] for s in ("dev", "test")}
seen_docs = {p["rel_path"] for p in json.loads((UNITED / "colab_ui/data/test/index.json").read_text())["pages"]}
seen = {x["family"] for x in rows if x["rel_path"] in seen_docs}


def take(side, family):
    """At most CAP pages of a family, those of round 1 first."""
    v = list(sure[side, family].values()); rng.shuffle(v); was = {(d, p) for s in before for d, p, *_ in before[s]}; v.sort(key=lambda x: (x["document"], x["page"]) not in was)
    return [[x["document"], x["page"], x["rel_path"], x["family"]] for x in v[:CAP]]


out = {"dev_exact": [], "test_exact": []}
for s, f in list(sure):
    if s != "train": out[f"{s}_exact"] += take(s, f)
move = sorted((f for s, f in sure if s == "train"), key=lambda f: hashlib.md5(f"round 2 {f}".encode()).hexdigest()); moved = C.Counter()
for f in sorted(move, key=lambda f: -min(CAP, len(sure["train", f]))):  # the large ones first, each to the smaller side
    s = "dev_exact" if f in seen or len(out["dev_exact"]) <= len(out["test_exact"]) else "test_exact"; out[s] += take("train", f); moved[s] += 1
out["dev_hard"] = old["dev_hard"]; fam = {k: {x[3] for x in v} for k, v in out.items()}
assert not fam["dev_exact"] & fam["test_exact"] and not fam["dev_hard"] & fam["test_exact"] and not fam["test_exact"] & seen
words = {(x["document"], x["page"]): x["words_key"] for x in rows}; keys = {k: {words[d, p] for d, p, *_ in v} - {""} for k, v in out.items()}; twice = keys["dev_exact"] & keys["test_exact"]
out["test_exact"] = [x for x in out["test_exact"] if words[x[0], x[1]] not in twice]
(HERE / "exp2.json").write_text(json.dumps(out | {"moved_out_of_train": sorted(move)}, indent=0))
for k, v in out.items(): print(k, len(v), "pages", len({x[3] for x in v}), "families; largest", [n for _, n in C.Counter(x[3] for x in v).most_common(5)])
print("moved", dict(moved), "| seen families among them", len(seen & set(move)), "| same words on both sides, taken out of test:", len(twice), "| round 1 pages kept:", {s: len({x[:2] for x in before[s]} & {(x[0], x[1]) for x in out[f'{s}_exact']}) for s in before})
