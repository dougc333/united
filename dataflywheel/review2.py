"""The review page of the last round: as review.py, with spec files, for the versions of colab2/last.py. No model.

    /Users/dc/geha/.venv/bin/python review2.py pictures    once: the dev pages with red boxes around the errors I put in
    /Users/dc/geha/.venv/bin/python review2.py RESULTS     RESULTS: a copy of the bucket's flywheel/out/last folder. Writes review2/*.json

Test pages appear as totals only, from last.json.
"""
import collections as C, io, json, multiprocessing as mp, os, sys, tempfile, zipfile
from pathlib import Path
from PIL import Image
HERE = Path(__file__).resolve().parent; ROUND, OUT = HERE / "rounds/round-2", HERE / "review2"; WORK, ZIP = ROUND / "harness/work", HERE / "colab2/last.zip"
VERSIONS = ("w0", "w0b", "w1", "w2"); CODE = ("code/last.py", "specs/all_tables.txt", "code/task.py", "code/rounds.py", "code/hard.py", "src/check_spec.py", "src/checks.py", "src/read_tables.py", "src/table_notes.py", "src/table_review.py", "src/blocks.py", "src/read_pymupdf.py", "src/page_html.py", "src/config.py")
write = lambda name, rows: (OUT / name).write_text("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows).replace("\ufffd", "\u25af") + "\n]\n")
pages = lambda: [{**json.loads(l), "set": s} for s in ("dev_exact", "dev_hard") for l in open(ROUND / f"{s}.jsonl")]
rel = lambda: {f"{d}/page-{p:03d}": r for s in ("dev_exact", "dev_hard") for d, p, r, _ in json.loads((HERE / "exp2.json").read_text())[s]}


def box(j):
    import synthetic_errors as S
    S.STEPS, S.ZIP, S.SIZE, S.OUT = (3, 4, 4, 5), ZIP, (900, 60), OUT
    return S.one(j)


def draw():
    import pictures
    OUT.mkdir(exist_ok=True); r, P = rel(), pages()
    with mp.get_context("spawn").Pool(8) as pool: got = pool.map(box, [(p, r[p["key"]]) for p in P if p["kind"] != "real"], 2)
    with zipfile.ZipFile(ZIP) as z:
        for p in P:
            if p["kind"] == "real": im = Image.open(io.BytesIO(z.read(f"work/pictures/{p['file']}.jpg"))); im.thumbnail((1000, 1000)); im.save(OUT / f"{p['file']}.jpg", quality=65)
    (OUT / "where.json").write_text(json.dumps(pictures.pack([OUT / f"{p['file']}.jpg" for p in P], OUT, 20))); (OUT / "errors.json").write_text(json.dumps({g["key"]: [e[0] for e in g["errors"]] for g in got}, ensure_ascii=False))
    print(len(got), "damaged pages,", sum(len(g["errors"]) for g in got), "errors,", sum(g["lost"] > 0 for g in got), "pages with a cell without a box")


def main(results):
    results = Path(results).resolve(); os.chdir(WORK); sys.path[:0] = [str(WORK / "code"), str(WORK / "src")]
    import hard, rounds, task
    P, r = pages(), rel(); by = {p["key"]: p for p in P}; where, errors = (json.loads((OUT / n).read_text()) for n in ("where.json", "errors.json")); got = {}
    for v in VERSIONS:
        for s in ("dev_exact", "dev_hard"):
            if (f := results / f"{v}-{s}.jsonl").exists(): got.update({(v, x["key"]): x for x in map(json.loads, open(f))})

    def wrong_rows(blocks, right):
        left, bad = C.Counter(task.rows_of(right)), []
        for i, b in enumerate(blocks):
            if b["type"] != "table": continue
            rows = [[task.cell(c) for c in q] for q in b["rows"]]; keep = [j for j in range(len(rows[0])) if any(q[j] for q in rows)]
            for n, q in enumerate(rows):
                q = [q[j] for j in keep]
                while q and not q[-1]: q.pop()
                if not q: continue
                if left[tuple(q)] > 0: left[tuple(q)] -= 1
                else: bad.append([i, n])
        return bad

    jobs = [(v, k) for v, k in got if by[k]["kind"] == "real"]; cache = results / "../checked.json"; seen = json.loads(cache.read_text()) if cache.exists() else {}; new = [j for j in jobs if " ".join(j) not in seen]
    if new:
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ZIP) as z:
            for f in {by[k]["file"] for _, k in new}: z.extract(f"work/pdf/{f}.pdf", tmp)
            with mp.get_context("spawn").Pool(8) as pool: seen.update({" ".join(j): x["fail"] for j, (_, x) in zip(new, pool.map(hard.one, [(k, f"{tmp}/work/pdf/{by[k]['file']}.pdf", task.parse(got[v, k]["text"])) for v, k in new]))})
        cache.write_text(json.dumps(seen, ensure_ascii=False))
    answers, wrong = [], C.defaultdict(dict)
    for (v, k), x in got.items():
        p, blocks = by[k], task.parse(x["text"]); said = x.get("said") or []
        a = {"file": p["file"], "version": v, "blocks": blocks, "tries": x["tries"], "end": x["end"], "specs": x.get("specs") or [], "faults": seen[f"{v} {k}"] if p["kind"] == "real" else (min((t for t in said if t is not None), key=len, default=[]) if v == "w2" else None)}
        if "answer" in p: a["wrong"] = wrong[v][k] = task.score(blocks, p["answer"])["wrong"]; a["rows"] = wrong_rows(blocks or [], p["answer"])
        answers.append(a)
    write("pages.json", [{"file": p["file"], "set": p["set"], "kind": p["kind"], "pdf": r[p["key"]], "page": int(p["key"][-3:]), "stored": task.readable(p["stored"]).strip(), "draft": p["draft"], "answer": p.get("answer"), "errors": errors.get(p["key"], []),
        "draft_rows": wrong_rows(p["draft"], p["answer"]) if p.get("answer") else [], "part": where[p["file"]]} for p in P])
    write("answers.json", answers); write("specs.json", [{"name": json.loads(f.read_text())["table"], "text": f.read_text()} for f in sorted((WORK / "specs").glob("*.json"))]); write("code.json", [{"name": n, "text": (WORK / n).read_text()} for n in CODE])
    fam, rates, total = {p["key"]: p["family"] for p in P}, [], sum(p["set"] == "dev_exact" for p in P)
    for v in VERSIONS:
        w = wrong[v]; done = len(w); full = done == total; lo, hi = rounds.spread(w, fam) if full else (None, None)
        rates.append({"set": "dev", "version": v, "pages": total, "done": done, "wrong": sum(w.values()) if done else None, "fixed": sum(wrong["w0"].get(k, False) and not x for k, x in w.items()), "broken": sum(x and not wrong["w0"].get(k, True) for k, x in w.items()), "low": lo, "high": hi, "unread": sum(task.parse(got[v, k]["text"]) is None for k in w),
            "kinds": {k: [sum(x for q, x in w.items() if by[q]["kind"] == k), sum(by[q]["kind"] == k for q in w)] for k in ("table", "both", "words", "garbled", "scan")} if full else None})
        h = [q for (u, q) in jobs if u == v]; rates.append({"set": "real", "version": v, "pages": 100, "done": len(h), "pass": sum(not seen[f"{v} {q}"] for q in h) if h else None})
    f = results / "last.json"; res = json.loads(f.read_text()) if f.exists() else None
    for x in (res or {}).get("points", []):
        if x["set"] == "test_exact": rates.append({"set": "test", "version": x["version"], "pages": x["pages"], "done": x["pages"], "wrong": x["wrong"], "low": x["low"], "high": x["high"]})
        if x["set"] == "dev_exact": mine = next(q for q in rates if q["set"] == "dev" and q["version"] == x["version"]); assert mine["wrong"] == x["wrong"], (x, mine)
    if res: rates.append({"set": "end", "finished": res.get("finished", False), **{k: res.get(k) for k in ("best", "baseline", "success", "chance", "test_chance", "same_answers")}})
    if (f := results / "../hours.json").exists(): rates.append({"set": "saved", "at": json.loads(f.read_text())[0][2]})
    write("rates.json", rates); print(len(P), "pages;", len(answers), "answers"); print(*rates, sep="\n")


if __name__ == "__main__": draw() if sys.argv[1] == "pictures" else main(sys.argv[1])
