"""Draw the pages of the first experiment from pages.jsonl. Uses no model.   /Users/dc/geha/.venv/bin/python pick_exp1.py -> exp1.json

Answers are used only when every table of the page was read the same way by two unrelated readers: the lines drawn in the PDF and Docling.
One page for each set of equal words. No train page has a figure, because the words inside a figure are not
in the answers. The real hard pages all have usable stored text: without it the code checks can't judge a page. At most 300 train pages and 25 dev pages from one family.
"""
import collections as C, csv, json, random, re, sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE, OUT2 = Path(__file__).resolve().parent, Path("/Users/dc/plan_united/out_batch2")
rng = random.Random(20261225)


def blocks(x): return json.loads((OUT2 / x["document"] / f"page-{x['page']:03d}/blocks.json").read_text())


def tables(x): return [t.get("how") or "" for t in blocks(x) if t["type"] == "table"]


def draw(rows, n, cap):
    rows = rows[:]; rng.shuffle(rows); seen, fam, out = set(), C.Counter(), []
    for x in rows:
        k = x["words_key"] or (x["document"], x["page"])
        if len(out) < n and k not in seen and fam[x["family"]] < cap: seen.add(k); fam[x["family"]] += 1; out.append(x)
    return out


with open("/Users/dc/plan_united/harness/runs/spec-check/findings.csv", encoding="utf-8-sig") as f:  # code's tables that the spec check found wrong: no answers from those pages
    ERRORS = {(r["document"], int(re.sub(r"\D", "", r[k]))) for r in csv.DictReader(f) for k in ("page", "wrong_page") if r.get(k) and re.search(r"\d", r[k])}
rows = [json.loads(l) for l in open(HERE / "pages.jsonl")]
code = [x for x in rows if x["status"] == "passed by code" and x["tables"]]
with ThreadPoolExecutor(8) as pool: how = list(pool.map(tables, code))
sure = [x for x, h in zip(code, how) if h and all("agrees with docling" in t for t in h) and (x["document"], x["page"]) not in ERRORS]
key = lambda x: x["words_key"] or (x["document"], x["page"])
print("table pages both readers agree on, distinct:", {s: len({key(x) for x in sure if x["side"] == s}) for s in ("train", "dev", "known", "test")},
      "families:", {s: len({x["family"] for x in sure if x["side"] == s}) for s in ("train", "dev", "known", "test")})
of = lambda pool, side: [x for x in pool if x["side"] == side]
why = {(d, p): w for d, p, w in sqlite3.connect("file:/Users/dc/plan_united/out_batch2/run.db?mode=ro", uri=True).execute("select document, page, why from pages")}
plain = lambda pool: [x for x in pool if not any(b["type"] == "figure" for b in blocks(x)) and len(json.dumps(blocks(x))) < 60000]
usable = lambda x: not re.search("garbled|scan|no text|two scripts|broken into letters", why[x["document"], x["page"]])
text = [x for x in rows if x["status"] == "passed by code" and not x["tables"] and x["words_key"]]
pick = {"train_tables": draw(plain(of(sure, "train")), 1200, 300), "train_text": draw(plain(of(text, "train")), 300, 60), "dev_exact": draw(of(sure, "dev"), 200, 25), "test_exact": draw(of(sure, "test"), 200, 25),
        "dev_hard": draw([x for x in of(rows, "dev") if x["status"] == "for the model" and usable(x)], 100, 25)}
assert not {x["family"] for k in ("dev_exact", "dev_hard", "test_exact") for x in pick[k]} & {x["family"] for k in ("train_tables", "train_text") for x in pick[k]}
(HERE / "exp1.json").write_text(json.dumps({k: [[x["document"], x["page"], x["rel_path"], x["family"]] for x in v] for k, v in pick.items()}, indent=0))
for k, v in pick.items(): print(k, len(v), "pages,", len({x["family"] for x in v}), "families")
