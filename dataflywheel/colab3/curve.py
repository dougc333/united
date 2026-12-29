"""One point of the learning curve: the running model reads the dev pages (and test, if told so) exactly as the baseline w0 of the repaired last round does.
    python curve.py WORK OUT PAGES dev|test SIZES       PAGES: how many pages this model was trained on, 0 for the untrained one"""
import json, multiprocessing as mp, sys, time, urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import hard, last, last2, rounds, task  # last2 forbids empty pages in the forced format


def main(work, out, size, sets, sizes):
    until = time.time() + 3600; v = f"n{size}"; rounds.VERSIONS, rounds.read, rounds.AT_ONCE = {v: (False, 0)}, last.read, 32
    name = json.load(urllib.request.urlopen(rounds.URL + "/v1/models", timeout=20))["data"][0]["id"]; f = out / "curve.json"; res = json.loads(f.read_text()) if f.exists() else {"points": []}
    res["points"] = [p for p in res["points"] if p["size"] != size]; first = {}
    with ProcessPoolExecutor(8, mp_context=mp.get_context("spawn")) as checks:
        for s in ("dev_exact", "dev_hard") + (("test_exact",) if sets == "test" else ()):
            pages = [json.loads(l) for l in open(work / f"{s}.jsonl")]; t = time.time(); got = rounds.run(v, pages, out / f"{v}-{s}.jsonl", name, work, checks, until); parsed = {k: task.parse(g["text"]) for k, g in got.items()}
            if s == "dev_hard":
                r = list(checks.map(hard.one, [(p["key"], str(work / "pdf" / f"{p['file']}.pdf"), parsed[p["key"]]) for p in pages])); n = sum(not x["fail"] for _, x in r)
                res["points"].append({"size": size, "set": s, "pages": len(r), "pass": n}); print(f"{size} training pages, real hard pages: {n} of {len(r)} pass the code checks", flush=True); continue
            score = {p["key"]: task.score(parsed[p["key"]], p["answer"]) for p in pages}; wrong = {k: x["wrong"] for k, x in score.items()}; n = sum(wrong.values()); lo, hi = rounds.spread(wrong, {p["key"]: p["family"] for p in pages})
            q = {"size": size, "set": s, "pages": len(wrong), "wrong": n, "low": lo, "high": hi, "unreadable": sum(b is None for b in parsed.values()), "cells": sum(x["cells_right"] for x in score.values()) / sum(x["cells"] for x in score.values())}
            if size:
                was = {r["key"]: task.score(task.parse(r["text"]), a)["wrong"] for r in map(json.loads, open(out / f"n0-{s}.jsonl")) for a in [next(p["answer"] for p in pages if p["key"] == r["key"])]}
                q["fixed"], q["broken"] = sum(was[k] and not wrong[k] for k in wrong), sum(wrong[k] and not was[k] for k in wrong); q["chance"] = task.by_chance(q["fixed"], q["broken"])
            res["points"].append(q); print(f"{size} training pages, {s.split('_')[0]}: {n} of {len(wrong)} pages with a wrong table = {n / len(wrong):.1%} (95% range {lo:.0%} to {hi:.0%}), {q['cells']:.1%} of cells right, {q['unreadable']} unreadable"
                + (f"; {q['fixed']} fixed and {q['broken']} broken against the untrained model, chance {q['chance']:.3f}" if size else "") + f"; {(time.time() - t) / 60:.0f} min", flush=True)
    f.write_text(json.dumps(res, indent=1)); chart(res, sizes, out / "curve.png"); (out / f"{v}.done").write_text("ok")


def chart(res, sizes, f):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4), dpi=160)
    for s, c, dx in (("dev_exact", "#257de0", -1), ("test_exact", "#f47230", 1)):
        q = sorted((p for p in res["points"] if p["set"] == s), key=lambda p: p["size"]); x = [p["size"] + dx * max(sizes) * .006 for p in q]; y = [100 * p["wrong"] / p["pages"] for p in q]
        if not q: continue
        ax.errorbar(x, y, [[max(0, a - 100 * p["low"]) for a, p in zip(y, q)], [max(0, 100 * p["high"] - a) for a, p in zip(y, q)]], color=c, marker="o", ms=8, lw=2, ls="-" if s == "dev_exact" else "none", capsize=4, label=f"{s.split('_')[0]} ({q[0]['pages']} pages)")
        for a, b in zip(x, y): ax.annotate(f"{b:.0f}%", (a, b), xytext=(-30 if dx < 0 else 9, 6), textcoords="offset points")
    ax.set_xticks([0, *sizes], ["0\nuntrained", *map(str, sizes)]); ax.set_xlim(-.12 * max(sizes), 1.12 * max(sizes)); ax.set_ylim(0); ax.set_xlabel("training pages"); ax.set_ylabel("pages with a wrong table, %"); ax.legend(frameon=False); ax.spines[["top", "right"]].set_visible(False); fig.tight_layout(); fig.savefig(f)


if __name__ == "__main__": main(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], json.loads(sys.argv[5]))
