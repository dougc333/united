"""How many safe training pages there are so far: batch 2 without the families moved to dev and test, plus corpus/read.jsonl. No model."""
import collections as C, csv, json, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE, O = Path(__file__).resolve().parent, Path("/Users/dc/plan_united/out_batch2")
safe = lambda how: bool(how) and all("agrees with docling" in h for h in how)



def spanish(blocks):
    """More common Spanish than English words on the page. The person wants English pages only."""
    from corpus_keys import EN, ES
    w = [x.strip(".,:;()").lower() for b in blocks for x in ((b.get("text") or "") + " " + " ".join(c or "" for r in b.get("rows") or [] for c in r)).split()]
    return sum(x in ES for x in w) > sum(x in EN for x in w)


def placed(v):
    """Only the pages where both readers put every text in the same row and column (position.py)."""
    from multiprocessing import Pool
    import position
    with Pool(4) as pool: ok = pool.starmap(position.holds, [([b for b in x["blocks"] if b["type"] == "table"], x["rel"], x["page"]) for x in v], 20)
    return [x for x, y in zip(v, ok) if y]
KINDS = {l.rstrip("\n").split("\t")[3]: l.split("\t")[0] for l in open("/Users/dc/plan_united/planning/batch2_kinds.tsv")}


def batch2():
    with open("/Users/dc/plan_united/harness/runs/spec-check/findings.csv", encoding="utf-8-sig") as f: ERRORS = {(r["document"], int(re.sub(r"\D", "", r[k]))) for r in csv.DictReader(f) for k in ("page", "wrong_page") if r.get(k) and re.search(r"\d", r[k])}
    e = json.loads((HERE / "exp2.json").read_text()); shut = set(e["moved_out_of_train"]) | {x[3] for s in ("dev_exact", "test_exact", "dev_hard") for x in e[s]}
    rows = [json.loads(l) for l in open(HERE / "pages.jsonl")]; held = {x["words_key"] for x in rows if x["words_key"] and (x["side"] in ("dev", "test", "known") or x["family"] in shut)}
    v = [x for x in rows if x["side"] == "train" and x["status"] == "passed by code" and x["tables"] and x["family"] not in shut and x["words_key"] not in held and (x["document"], x["page"]) not in ERRORS]
    load = lambda x: json.loads((O / x["document"] / f"page-{x['page']:03d}/blocks.json").read_text())
    with ThreadPoolExecutor(8) as pool: b = list(pool.map(load, v))
    out, seen = [], set()
    for x, bl in zip(v, b):
        k = x["words_key"] or (x["document"], x["page"])
        if k in seen or spanish(bl) or not safe([t.get("how") or "" for t in bl if t["type"] == "table"]) or any(t["type"] == "figure" for t in bl) or len(json.dumps(bl)) >= 60000: continue
        seen.add(k); out.append({"rel": x["rel_path"], "page": x["page"], "family": x["family"], "kind": KINDS.get(x["rel_path"], "other"), "document": x["document"], "blocks": bl, "key": x["words_key"]})
    return out


def rest(): return [x for l in open(HERE / "corpus/read.jsonl") if (x := json.loads(l))["status"] == "passed by code" and safe(x["how"]) and not x["figure"] and len(json.dumps(x["blocks"])) < 60000]


def layout(x):
    """Pages count as one layout when they are in one family and their tables have the same number of columns and the same first row."""
    return x["family"], tuple(sorted((len(t["rows"][0]), " ".join(re.sub(r"[\d$.,%]+", "#", " ".join(t["rows"][0])).split()).lower()[:80]) for t in x["blocks"] if t["type"] == "table"))


if __name__ == "__main__":
    for name, v in ("batch 2", batch2()), ("rest of the corpus", rest()):
        a = len(v); v = placed(v); print(f"{name}: {a} pages with the same text in both readers, {len(v)} of them also at the same places")
        print(name, len(v), "pages,", len({x["family"] for x in v}), "families,", len({layout(x) for x in v}), "layouts")
        for k in sorted({x["kind"] for x in v}):
            f = C.Counter(x["family"] for x in v if x["kind"] == k); print(f"   {k:32}{sum(f.values()):6} pages {len(f):4} families, {len({layout(x) for x in v if x['kind'] == k}):5} layouts, largest {[n for _, n in f.most_common(4)]}, capped", {c: sum(min(c, n) for n in f.values()) for c in (100, 300, 1000)})
