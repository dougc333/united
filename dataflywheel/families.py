"""Put every batch 2 page in train, dev or test by document family. Uses no model and changes nothing outside this folder.

    /Users/dc/geha/.venv/bin/python families.py          writes pages.jsonl (one line per page) and split.json (the summary)

Two documents are one family when their names are equal without numbers, dates, state and language codes, or when they share pages: at least
two pages and at least a fifth of the shorter document have the same words (numbers ignored). Pages found in more than 30 documents, such as
notices, don't join documents. A whole family goes to one side. After that, a train page whose words also stand in dev or test is dropped,
and so on down the line train, dev, known, test.

A family with over 5% of all pages would decide the score by itself, so it can't be in test. One in eight of its documents, and those with one of
the 112 hard pages, are held back as "known": a second score for new documents in a layout the model has trained on.
"""
import collections as C, hashlib, json, re, sqlite3, sys
from multiprocessing import Pool
from pathlib import Path
import pymupdf
pymupdf.TOOLS.mupdf_display_errors(False)
HERE, PLAN, UNITED = Path(__file__).resolve().parent, Path("/Users/dc/plan_united"), Path("/Users/dc/united")
STATES = "al ak az ar ca co ct de dc fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny nc nd oh ok or pa ri sc sd tn tx ut vt va wa wv wi wy"
DROP = set(STATES.split()) | set("en es sp eng spa english spanish spring summer fall winter final web new rev v".split())
PARTS, SEED = ("train", "dev", "known", "test"), "2026-12-25"
HELD = {"train": ("dev", "known", "test"), "dev": ("known", "test"), "known": ("test",), "test": ()}  # a page is dropped when its words stand in one of these


def name(rel):
    s = re.sub(r"[a-f0-9]{8,}|[HRSY]\d{4}", " ", Path(rel).stem); s = re.sub(r"[^a-z]+", " ", s.lower()).split()
    s = [w for w in s if w not in DROP]
    return " ".join(s) if len("".join(s)) >= 5 or "eg" in s else ""  # "eg": the yearly enrollment guides, one template in English and Spanish


def one(rel):
    out = []
    with pymupdf.open(UNITED / rel) as d:
        for p in d:
            w = sorted(x.lower() for x in p.get_text().split() if not re.search(r"\d", x))
            out.append(hashlib.md5(" ".join(w).encode()).hexdigest()[:16] if len(w) >= 25 else "")
    return rel, out


def main():
    db = sqlite3.connect(f"file:{PLAN / 'out_batch2/run.db'}?mode=ro", uri=True)
    pages = db.execute("select document, page, rel_path, status, tables from pages order by 1, 2").fetchall()
    rels = sorted({r for _, _, r, _, _ in pages})
    cache = HERE / ".page_keys.json"
    if cache.exists(): keys = json.loads(cache.read_text())
    else:
        with Pool(6) as pool: keys = dict(pool.imap_unordered(one, rels, 4))
        cache.write_text(json.dumps(keys))
    parent = {r: r for r in rels}
    def root(x):
        while parent[x] != x: parent[x] = x = parent[parent[x]]
        return x
    names, where = C.defaultdict(list), C.defaultdict(set)
    for r in rels:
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
        if n >= 2 and n >= 0.2 * min(len(keys[a]), len(keys[b])): parent[root(a)] = root(b)
    fam = C.defaultdict(list)
    for r in rels: fam[root(r)].append(r)
    # the 112 hard pages that Opus reads and the 209 Colab test pages
    hard = json.loads((UNITED / "colab_ui/data/hard/index.json").read_text())["pages"]; seen = json.loads((UNITED / "colab_ui/data/test/index.json").read_text())["pages"]
    hard_docs, seen_docs = {p["rel_path"] for p in hard}, {p["rel_path"] for p in seen}
    side, big = {}, 0.05 * len(pages)
    for f, rs in fam.items():
        u = int(hashlib.md5((SEED + min(rs)).encode()).hexdigest(), 16) % 1000 / 1000
        if any(r in seen_docs for r in rs): side[f] = "dev" if any(r in hard_docs for r in rs) else "train"  # pages people and prompts have already seen can't be test
        elif any(r in hard_docs for r in rs): side[f] = "test" if u < .75 else "dev"
        else: side[f] = "train" if u < .8 else "dev" if u < .88 else "test"
        if sum(len(keys[r]) for r in rs) > big: side[f] = "train"  # a family over 5% of all pages would decide the score by itself
    of, hash_of = {}, lambda r: int(hashlib.md5((SEED + r).encode()).hexdigest(), 16)
    for f, rs in fam.items():
        large = sum(len(keys[r]) for r in rs) > big
        for r in rs: of[r] = "known" if large and r not in seen_docs and (r in hard_docs or hash_of(r) % 8 == 0) else side[f]
    out_agreed = {(x["document"], x["page"]) for x in json.loads((PLAN / "planning/leave_out_agreed.json").read_text())}
    held = {s: {keys[r][p - 1] for _, p, r, _, _ in pages if of[r] == s} - {""} for s in PARTS}
    rows, dropped = [], C.Counter()
    for doc, p, r, status, tables in pages:
        s, k = of[r], keys[r][p - 1]
        if (doc, p) in out_agreed: continue
        if k and any(k in held[x] for x in HELD[s]): dropped[s] += 1; continue
        rows.append({"document": doc, "page": p, "rel_path": r, "family": hashlib.md5(root(r).encode()).hexdigest()[:8], "side": s, "status": status, "tables": tables, "words_key": k})
    (HERE / "pages.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
    hk = {(p["document"], p["page"]) for p in hard}
    size = sorted(((sum(len(keys[r]) for r in rs), len(rs), side[f], Path(rs[0]).name) for f, rs in fam.items()), reverse=True)
    summary = {"documents": len(rels), "families": len(fam), "largest": size[:12], "dropped_copies": dropped, "of_the_112_dropped": 0, "sides": {}}
    for s in PARTS:
        x = [y for y in rows if y["side"] == s]; ok = [y for y in x if y["status"] == "passed by code"]
        summary["sides"][s] = {"families": len({y["family"] for y in x}), "documents": len({y["document"] for y in x}), "pages": len(x), "read_by_code": len(ok), "with_tables_read_by_code": sum(y["tables"] > 0 for y in ok),
            "distinct_with_tables": len({y["words_key"] or (y["document"], y["page"]) for y in ok if y["tables"] > 0}), "hard": len(x) - len(ok), "distinct_hard": len({y["words_key"] or (y["document"], y["page"]) for y in x if y["status"] != "passed by code"}),
            "of_the_112": sum((y["document"], y["page"]) in hk for y in x), "families_with_hard_pages": len({y["family"] for y in x if y["status"] != "passed by code"})}
    summary["of_the_112_dropped"] = len(hk) - sum(x["of_the_112"] for x in summary["sides"].values())
    (HERE / "split.json").write_text(json.dumps(summary, indent=1)); print(json.dumps(summary, indent=1))


if __name__ == "__main__": main()
