"""One model on the pages of the last round: the untrained 27B ("u") or the trained one ("t").   python point.py WORK OUT u|t
u0, t0: picture, stored words and draft, one try (dev, test and the real hard pages).   u2, t2: the same with rules, spec files and code checks, on the real hard pages only."""
import json, multiprocessing as mp, sys, time, urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import hard, last, last2, rounds, task  # last2 forbids empty pages in the forced format


def main(work, out, who):
    until = time.time() + 2 * 3600; out.mkdir(parents=True, exist_ok=True); last.load(work / "specs"); rounds.VERSIONS, rounds.read, rounds.AT_ONCE = {f"{who}0": (False, 0), f"{who}2": (True, 2)}, last.read, 32
    name = json.load(urllib.request.urlopen(rounds.URL + "/v1/models", timeout=20))["data"][0]["id"]; f = out / "gap.json"; res = json.loads(f.read_text()) if f.exists() else {"points": []}; res["points"] = [p for p in res["points"] if p["version"][0] != who]
    with ProcessPoolExecutor(8, mp_context=mp.get_context("spawn")) as checks:
        for v, s in ((f"{who}0", "dev_exact"), (f"{who}0", "dev_hard"), (f"{who}2", "dev_hard"), (f"{who}0", "test_exact")):
            pages = [json.loads(l) for l in open(work / f"{s}.jsonl")]; t = time.time(); got = rounds.run(v, pages, out / f"{v}-{s}.jsonl", name, work, checks, until); parsed = {k: task.parse(g["text"]) for k, g in got.items()}; label = "untrained 27B" if who == "u" else "trained 27B"
            if s == "dev_hard":
                r = list(checks.map(hard.one, [(p["key"], str(work / "pdf" / f"{p['file']}.pdf"), parsed[p["key"]]) for p in pages])); n = sum(not x["fail"] for _, x in r)
                res["points"].append({"version": v, "set": s, "pages": len(r), "pass": n, "unreadable": sum(b is None for b in parsed.values())}); print(f"{label}{' with rules and checks' if v[1] == '2' else ''}, real hard pages: {n} of {len(r)} pass the code checks; {(time.time() - t) / 60:.0f} min", flush=True); continue
            wrong = {p["key"]: task.score(parsed[p["key"]], p["answer"])["wrong"] for p in pages}; n = sum(wrong.values()); lo, hi = rounds.spread(wrong, {p["key"]: p["family"] for p in pages}); q = {"version": v, "set": s, "pages": len(wrong), "wrong": n, "low": lo, "high": hi, "unreadable": sum(b is None for b in parsed.values())}
            if who == "t":
                right = {p["key"]: p["answer"] for p in pages}; was = {r["key"]: task.score(task.parse(r["text"]), right[r["key"]])["wrong"] for r in map(json.loads, open(out / f"u0-{s}.jsonl"))}
                q["fixed"], q["broken"] = sum(was[k] and not wrong[k] for k in wrong), sum(wrong[k] and not was[k] for k in wrong); q["chance"] = task.by_chance(q["fixed"], q["broken"])
            res["points"].append(q); print(f"{label}, {s.split('_')[0]}: {n} of {len(wrong)} pages with a wrong table = {n / len(wrong):.1%} (95% range {lo:.0%} to {hi:.0%}), {q['unreadable']} unreadable" + (f"; {q['fixed']} fixed and {q['broken']} broken against the untrained model, chance {q['chance']:.3f}" if who == "t" else "") + f"; {(time.time() - t) / 60:.0f} min", flush=True)
    f.write_text(json.dumps(res, indent=1)); (out / f"{who}.done").write_text("ok")


if __name__ == "__main__": main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
