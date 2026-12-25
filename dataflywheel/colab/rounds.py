"""Harness rounds with the model that is running, no training.   python rounds.py WORK OUT MINUTES [NAME=VERSION ...]

    v0  the page picture, one try
    v1  v0, then the code checks: what doesn't fit the PDF goes back to the model, at most two times
    v2  v1 with the upper and lower part of the page enlarged in place of the whole page

All versions run on dev. The one with the fewest dev pages with a wrong table is the round's result, if it beats v0. Only then v0 and that
version run on the test pages, once; for test only totals are printed. Every answer is saved at once, and finished pages are skipped.
Limits: 6,000 tokens an answer, 5 minutes a call, no second try for a long answer.
"""
import base64, json, multiprocessing as mp, random, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
import hard, task
MAX_TOKENS, CALL_SECONDS, AT_ONCE, URL = 6000, 300, 24, "http://127.0.0.1:8000"
VERSIONS = {"v0": {"parts": False, "corrections": 0}, "v1": {"parts": False, "corrections": 2}, "v2": {"parts": True, "corrections": 2}}
AGAIN = """A program compared your blocks with the PDF and remarks the following. It can be mistaken: look at the picture for each remark, and change only what the picture shows to be wrong. Return the whole page again as JSON.
"""


class Down(Exception): pass


def talk(name, messages):
    body = {"model": name, "temperature": 0, "max_tokens": MAX_TOKENS, "chat_template_kwargs": {"enable_thinking": False}, "messages": messages}
    for attempt in (1, 2, 3):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=CALL_SECONDS) as r: v = json.load(r)
            return v["choices"][0]["message"]["content"] or "", v["choices"][0]["finish_reason"], v["usage"]["completion_tokens"]
        except urllib.error.HTTPError as e: return "", f"refused {e.code}: {e.read()[:200].decode(errors='ignore')}", 0
        except OSError as e:
            if isinstance(e, TimeoutError) or "timed out" in str(e): return "", "over 5 minutes", 0
            if attempt == 3: raise Down(str(e))
            time.sleep(10)


def read(p, v, name, work, checks):
    """One page with one version. The code checks see the PDF's own words only where the page's stored words are sound: never on a page whose words were spoiled."""
    files = [f"{p['file']}-a.jpg", f"{p['file']}-b.jpg"] if v["parts"] else [f"{p['file']}.jpg"]
    pics = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode((work / "pictures" / f).read_bytes()).decode()}} for f in files]
    note = "The two pictures are the upper and the lower part of the same page; the strip in the middle is on both.\n\n" if v["parts"] else ""
    msgs = [{"role": "system", "content": task.PROMPT}, {"role": "user", "content": pics + [{"type": "text", "text": note + task.question(p["stored"], p["draft"])}]}]
    tries, tokens = [], 0
    for n in range(1 + v["corrections"]):
        text, end, out = talk(name, msgs); tokens += out; blocks = task.parse(text)
        if blocks is None:
            if not tries: tries.append({"text": text, "end": end, "faults": None})
            break
        faults = checks.submit(hard.one, (p["key"], str(work / "pdf" / f"{p['file']}.pdf"), blocks)).result(timeout=300)[1]["fail"] if v["corrections"] and p["kind"] in ("table", "real") else []
        tries.append({"text": text, "end": end, "faults": faults})
        if not faults or len(tries) > 1 and text == tries[-2]["text"]: break
        msgs = msgs[:2] + [{"role": "assistant", "content": text}, {"role": "user", "content": AGAIN + "\n".join("- " + f[:300] for f in faults[:12])}]
    best = min(tries, key=lambda t: len(t["faults"]) if t["faults"] is not None else 99)
    return {"key": p["key"], "text": best["text"], "end": best["end"], "tries": len(tries), "out": tokens}


def run(v, pages, out, name, work, checks, until):
    have = {json.loads(l)["key"] for l in open(out)} if out.exists() else set(); lock, down = threading.Lock(), []
    def one(p):
        if time.time() > until or down: return
        t = time.time()
        try: r = read(p, VERSIONS[v], name, work, checks)
        except Down as e: down.append(str(e)); return
        with lock, open(out, "a") as f: f.write(json.dumps({**r, "seconds": round(time.time() - t, 1)}, ensure_ascii=False) + "\n")
    with ThreadPoolExecutor(AT_ONCE) as pool: list(pool.map(one, [p for p in pages if p["key"] not in have]))
    if down: sys.exit(f"The model server stopped answering ({down[0]}). Run the cell again to carry on.")
    got = {r["key"]: r for r in map(json.loads, open(out))} if out.exists() else {}
    if len(got) < len(pages): sys.exit("The time for this step is over. Run the cell again to carry on.")
    return got


def spread(values, families):
    """95% range of a share, by drawing whole document families again and again: pages of one family are alike."""
    fam = {}
    for k, w in values.items(): fam.setdefault(families[k], []).append(w)
    fam, rng, got = list(fam.values()), random.Random(1), []
    for _ in range(4000): x = [w for f in rng.choices(fam, k=len(fam)) for w in f]; got.append(sum(x) / len(x))
    got.sort(); return got[100], got[3899]


def main(work, out, minutes, name=None):
    until = time.time() + 60 * minutes; out.mkdir(parents=True, exist_ok=True)
    name = name or json.load(urllib.request.urlopen(URL + "/v1/models", timeout=20))["data"][0]["id"]
    sets = {s: [json.loads(l) for l in open(work / f"{s}.jsonl")] for s in ("dev_exact", "dev_hard", "test_exact")}
    families = {p["key"]: p["family"] for v in sets.values() for p in v}; res = {"model": name, "points": []}
    with ProcessPoolExecutor(8, mp_context=mp.get_context("spawn")) as checks:
        def measure(v, s):
            t = time.time(); got = run(v, sets[s], out / f"{v}-{s}.jsonl", name, work, checks, until)
            wrong = {p["key"]: task.score(task.parse(got[p["key"]]["text"]), p["answer"])["wrong"] for p in sets[s]}
            lo, hi = spread(wrong, families); n = sum(wrong.values())
            res["points"].append({"version": v, "set": s, "pages": len(wrong), "wrong": n, "low": lo, "high": hi, "unreadable": sum(task.parse(g["text"]) is None for g in got.values()), "tokens": sum(g["out"] for g in got.values())})
            print(f"{v} {s:10} {n:>3} of {len(wrong)} pages with a wrong table = {n / len(wrong):.0%} (95% range {lo:.0%} to {hi:.0%}); {res['points'][-1]['unreadable']} unreadable, {sum(g['end'] not in ('stop', 'length') for g in got.values())} failed calls; {(time.time() - t) / 60:.0f} min", flush=True); return wrong
        def chance(a, b): return task.by_chance(sum(a[k] and not b[k] for k in a), sum(b[k] and not a[k] for k in a))
        draft = {p["key"]: task.score(p["draft"], p["answer"])["wrong"] for p in sets["dev_exact"]}; print(f"draft without a model: {sum(draft.values())} of {len(draft)} dev pages wrong")
        dev = {v: measure(v, "dev_exact") for v in VERSIONS}
        for v in VERSIONS:  # real hard pages: no right answers, so only the share that passes the code checks
            got = run(v, sets["dev_hard"], out / f"{v}-dev_hard.jsonl", name, work, checks, until)
            r = list(checks.map(hard.one, [(p["key"], str(work / "pdf" / f"{p['file']}.pdf"), task.parse(got[p["key"]]["text"])) for p in sets["dev_hard"]]))
            n = sum(not x["fail"] for _, x in r); res["points"].append({"version": v, "set": "dev_hard", "pages": len(r), "pass": n}); print(f"{v} real hard dev pages: {n} of {len(r)} pass the code checks", flush=True)
        best = min(VERSIONS, key=lambda v: sum(dev[v].values())); res["best"] = best
        if sum(dev[best].values()) < sum(dev["v0"].values()):
            print(f"round 1 = {best}; chance that this dev gain is luck: {chance(dev['v0'], dev[best]):.3f}. Now the test pages, once.", flush=True)
            a, b = measure("v0", "test_exact"), measure(best, "test_exact"); res["test_chance"] = chance(a, b); print(f"chance that the test gain is luck: {res['test_chance']:.3f}")
        else: print("No version beats v0 on dev, so the test pages stay closed.")
    (out / "rounds.json").write_text(json.dumps(res, indent=1)); chart(res, out / "rounds.png")


def chart(res, f):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    pick = [("v0", "round 0\nas it is")] + ([(res["best"], f"round 1\nharness {res['best']}")] if res["best"] != "v0" else [])
    fig, ax = plt.subplots(figsize=(6, 4), dpi=160)
    for s, c, dx in (("dev_exact", "#2a6fdb", -.04), ("test_exact", "#d9480f", .04)):
        q = [next((x for x in res["points"] if x["version"] == v and x["set"] == s), None) for v, _ in pick]; at = [(i + dx, x) for i, x in enumerate(q) if x]
        if not at: continue
        y = [100 * x["wrong"] / x["pages"] for _, x in at]
        ax.errorbar([i for i, _ in at], y, [[max(0, v - 100 * x["low"]) for v, (_, x) in zip(y, at)], [max(0, 100 * x["high"] - v) for v, (_, x) in zip(y, at)]], color=c, marker="o", capsize=4, label=f"{s.split('_')[0]} ({at[0][1]['pages']} pages)")
        for v, (i, _) in zip(y, at): ax.annotate(f"{v:.0f}%", (i, v), xytext=(8 if dx > 0 else -30, 6), textcoords="offset points", color=c)
    ax.set_xticks(range(len(pick)), [n for _, n in pick]); ax.set_xlim(-.4, len(pick) - .6); ax.set_ylim(0, 100); ax.set_ylabel("pages with a wrong table, %"); ax.set_title(res["model"].split("/")[-1], fontsize=10); ax.legend(frameon=False); ax.spines[["top", "right"]].set_visible(False); fig.tight_layout(); fig.savefig(f)


if __name__ == "__main__": main(Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]))
