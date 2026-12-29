"""The review page of round 1: PDF page beside the HTML of each version, what was damaged, spec file, harness code, error rates. No model.

    /Users/dc/geha/.venv/bin/python review.py RESULTS      RESULTS: a copy of the bucket's flywheel/out folder. Writes review/*.json
    live.py does this again whenever Colab has saved something new, and serves the page. The pictures with red boxes come from synthetic_errors.py

Everything is scored with the frozen copy in rounds/round-1/harness (taken from the rounds.zip that Colab runs), not with colab/.
The test set appears as totals only, from rounds.json: nothing here opens a test page.
"""
import collections as C, io, json, multiprocessing as mp, os, random, sys, tempfile, zipfile
from pathlib import Path
from PIL import Image
import pictures
HERE = Path(__file__).resolve().parent; ROUND, OUT = HERE / "rounds/round-1", HERE / "review"; WORK = ROUND / "harness/work"
SPECS = Path("/Users/dc/plan_united/harness"); VERSIONS = ("v0", "v1", "v2")
CODE = ("code/rounds.py", "code/task.py", "code/hard.py", "src/checks.py", "src/read_tables.py", "src/table_notes.py", "src/table_review.py", "src/blocks.py", "src/read_pymupdf.py", "src/page_html.py", "src/config.py")


def main(results):
    results = Path(results).resolve(); os.chdir(WORK); sys.path[:0] = [str(WORK / "code"), str(WORK / "src"), str(SPECS)]
    import hard, rounds, task
    from table_harness.pipelines import check_spec
    specs = check_spec.load()
    write = lambda name, rows: (OUT / name).write_text("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows).replace("\ufffd", "\u25af") + "\n]\n")
    pages = [{**json.loads(l), "set": s} for s in ("dev_exact", "dev_hard") for l in open(ROUND / f"{s}.jsonl")]
    rel = {f"{d}/page-{p:03d}": r for v in json.loads((HERE / "exp1.json").read_text()).values() for d, p, r, _ in v}

    def wrong_rows(blocks, right):
        """[[block, row]] of the rows that the right answer doesn't have; a row counts as in task.score."""
        left, bad = C.Counter(task.rows_of(right)), []
        for i, b in enumerate(blocks):
            if b["type"] != "table": continue
            rows = [[task.cell(c) for c in r] for r in b["rows"]]; keep = [j for j in range(len(rows[0])) if any(r[j] for r in rows)]
            for n, r in enumerate(rows):
                r = [r[j] for j in keep]
                while r and not r[-1]: r.pop()
                if not r: continue
                if left[tuple(r)] > 0: left[tuple(r)] -= 1
                else: bad.append([i, n])
        return bad

    got = {}
    for v in VERSIONS:
        for s in ("dev_exact", "dev_hard"):
            f = results / f"{v}-{s}.jsonl"
            if f.exists(): got.update({(v, r["key"]): r for r in map(json.loads, open(f))})
    tmp = tempfile.TemporaryDirectory(); z = zipfile.ZipFile(HERE / "colab/rounds.zip"); by = {p["key"]: p for p in pages}
    for p in pages:
        if p["kind"] == "real" and not (pic := OUT / f"{p['file']}.jpg").exists():
            im = Image.open(io.BytesIO(z.read(f"work/pictures/{p['file']}.jpg"))); im.thumbnail((1400, 1400)); im.save(pic, quality=75)
        if any((v, p["key"]) in got for v in VERSIONS): z.extract(f"work/pdf/{p['file']}.pdf", tmp.name)
    # the code checks are only fair where the stored words are sound, as in the run itself
    jobs = [(v, k) for v, k in got if by[k]["kind"] in ("table", "real")]
    with mp.get_context("spawn").Pool(6) as pool:
        said = dict(zip(jobs, pool.map(hard.one, [(k, f"{tmp.name}/work/pdf/{by[k]['file']}.pdf", task.parse(got[v, k]["text"])) for v, k in jobs]))) if jobs else {}
    answers, wrong = [], C.defaultdict(dict)
    for (v, k), r in got.items():
        p, blocks = by[k], task.parse(r["text"]); a = {"file": p["file"], "version": v, "blocks": blocks, "tries": r["tries"], "end": r["end"], "faults": said[v, k][1]["fail"] if (v, k) in said else None}
        if "answer" in p: a["wrong"] = wrong[v][k] = task.score(blocks, p["answer"])["wrong"]; a["rows"] = wrong_rows(blocks or [], p["answer"])
        answers.append(a)
    if not (OUT / "where.json").exists():
        where = pictures.pack([(OUT if p["kind"] == "real" else HERE / "synthetic_errors") / f"{p['file']}.jpg" for p in pages], OUT, 12); (OUT / "where.json").write_text(json.dumps(where))
    where = json.loads((OUT / "where.json").read_text()); out = []
    for p in pages:
        base = p.get("answer") or p["draft"]
        fits = sorted({s["table"] for b in base if b["type"] == "table" for s, _, _ in check_spec.sections(b["rows"], specs)})
        out.append({"file": p["file"], "set": p["set"], "kind": p["kind"], "pdf": rel[p["key"]], "page": int(p["key"][-3:]), "stored": task.readable(p["stored"]).strip(), "draft": p["draft"], "answer": p.get("answer"),
                    "draft_rows": wrong_rows(p["draft"], p["answer"]) if p.get("answer") else [], "specs": fits, "part": where[p["file"]]})
    write("pages.json", out); write("answers.json", answers)
    write("specs.json", [{"name": f.stem, "text": f.read_text()} for f in sorted((SPECS / "specs/tables").glob("*.json")) if any(f.stem in p["specs"] for p in out)])
    write("code.json", [{"name": n, "text": (WORK / n).read_text()} for n in CODE])
    fam = {p["key"]: p["family"] for p in pages}; rates = []
    for v in VERSIONS:
        w = wrong[v]; done = len(w); full = done == 88
        lo, hi = rounds.spread(w, fam) if full else (None, None)
        rates.append({"set": "dev", "version": v, "pages": 88, "done": done, "wrong": sum(w.values()) if done else None, "fixed": sum(wrong["v0"].get(k, False) and not x for k, x in w.items()), "broken": sum(x and not wrong["v0"].get(k, True) for k, x in w.items()), "low": lo, "high": hi, "kinds": {k: [sum(x for q, x in w.items() if by[q]["kind"] == k), sum(by[q]["kind"] == k for q in w)] for k in ("table", "both", "words", "garbled", "scan")} if full else None})
        h = [q for q in by if by[q]["kind"] == "real" and (v, q) in said]; rates.append({"set": "real", "version": v, "pages": 100, "done": len(h), "pass": sum(not said[v, q][1]["fail"] for q in h) if h else None})
    f = results / "rounds.json"; res = json.loads(f.read_text()) if f.exists() else None
    for x in (res or {}).get("points", []):
        if x["set"] == "test_exact": rates.append({"set": "test", "version": x["version"], "pages": x["pages"], "done": x["pages"], "wrong": x["wrong"], "low": x["low"], "high": x["high"]})
        if x["set"] == "dev_exact":
            mine = next(r for r in rates if r["set"] == "dev" and r["version"] == x["version"]); assert mine["wrong"] == x["wrong"], (x, mine)
    if res: rates.append({"set": "end", "best": res["best"], "chance": res.get("test_chance")})
    if (f := results / "hours.json").exists(): rates.append({"set": "saved", "at": json.loads(f.read_text())[0][2]})
    write("rates.json", rates)
    print(len(out), "pages;", len(answers), "answers;", sum(bool(p["specs"]) for p in out), "pages fit a spec;", C.Counter(p["kind"] for p in out)); print(*rates, sep="\n")


if __name__ == "__main__": main(sys.argv[1])
