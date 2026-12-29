"""How far is the 27B from Opus on real hard pages? The same judge looks at every reader's page, without being told who made it.

    python gap/judge.py pages                    writes gap/pages.json and gap/opus_list.csv (pages Opus still has to read). No model.
    python gap/judge.py judge NAME ANSWERS       ANSWERS: a .jsonl of the 27B, or the word opus. Uses the Claude plan, stops at 80% of a window, carries on when started again
    python gap/judge.py report                   the comparison by gap/plan.md. No model.

The judge, its instructions and its look-up are a frozen copy of the ones of the Opus run (gap/home/src, 25 December 2026). Nothing is written outside gap/."""
import csv, json, re, sqlite3, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent; FLY = HERE.parent; sys.path[:0] = [str(HERE / "home/src"), str(FLY / "colab")]; sys.dont_write_bytecode = True
import opus_run as o, task
from read_hard import finish, look_up, plain
PLAN = Path("/Users/dc/plan_united"); OPUS = PLAN / "out_opus"
CONTENT = ("words", "numbers", "complete", "order", "table_grid", "table_cells")  # not "levels": the 27B was never asked for heading levels


def pages():
    e = json.loads((FLY / "exp2.json").read_text())["dev_hard"]; H = {(r["rel_path"], int(r["page"])): r for r in csv.DictReader(open(PLAN / "planning/hard_pages.csv", encoding="utf-8-sig"))}
    seen = {k for s in ("hard", "test") for k in json.loads(Path(f"/Users/dc/united/colab_ui/claude/{s}/pages.json").read_text())}  # Opus's instructions were written with these
    out, why = [], {"Spanish": 0, "used to write Opus's instructions": 0}
    for d, p, rel, fam in e:
        k = f"{d}/page-{p:03d}"
        if H[rel, p]["language"] != "English": why["Spanish"] += 1; continue
        if k in seen or (Path("/Users/dc/united/colab_ui/claude/hard-final") / k).exists(): why["used to write Opus's instructions"] += 1; continue
        out.append({"key": k, "rel": rel, "page": p, "family": fam})
    (HERE / "pages.json").write_text(json.dumps(out, indent=0)); todo = [x for x in out if not (OPUS / x["key"] / "try-1.json").exists()]
    with open(HERE / "opus_list.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, next(iter(H.values()))); w.writeheader(); w.writerows(H[x["rel"], x["page"]] for x in todo)
    print(len(out), "pages,", len({x["family"] for x in out}), "families | left out:", why, "| Opus has read", len(out) - len(todo), "and still has to read", len(todo))


def answers(name):
    """key -> blocks. For Opus its first try: the 27B gets no help from another model either."""
    P = json.loads((HERE / "pages.json").read_text())
    if name == "opus": return {x["key"]: json.loads(f.read_text())["blocks"] for x in P if (f := OPUS / x["key"] / "try-1.json").exists()}
    got = {r["key"]: task.parse(r["text"]) for r in map(json.loads, open(name))}; return {x["key"]: finish(got[x["key"]] or []) for x in P}


def judge(name, source):
    out = HERE / "judged" / name; out.mkdir(parents=True, exist_ok=True); got = answers(source); claude, failed, t0 = o.Claude(), [], time.time()
    P = [x for x in json.loads((HERE / "pages.json").read_text()) if x["key"] in got]
    def one(x):
        f = out / (x["key"].replace("/", "__") + ".json")
        if f.exists(): return
        b = got[x["key"]]
        if not b: f.write_text(json.dumps({"key": x["key"], "serious": ["no answer"], "issues": []})); return
        try:
            images, stored = o.pictures(x["rel"], x["page"])
            v, spent = claude.talk(images, "The HTML:\n" + plain(b), "judge", lambda v: set(v["answers"]) >= set(o.QUESTIONS) and isinstance(v["issues"], list))
            v["issues"] = [{**i, **{k: re.sub(r"</?[a-z][^<>]*>", " ", str(i.get(k) or "")).strip() for k in ("printed", "shown", "why", "block")}} for i in v["issues"] if isinstance(i, dict) and i.get("question") in o.QUESTIONS]
            for i in v["issues"]: i["check"] = look_up(i, b, stored["text"]); i["serious"] = bool(i.get("serious")) or i["question"] in o.RUN["judge"]["always_serious"]
            f.write_text(json.dumps({"key": x["key"], "serious": sorted({i["question"] for i in v["issues"] if i["serious"] and i["check"] != "false"}), "issues": v["issues"], "tokens": spent}, ensure_ascii=False))
        except o.PlanUsed: pass
        except Exception as e: failed.append(f"{x['key']}: {e!r}"[:300])
    with ThreadPoolExecutor(4) as ex: list(ex.map(one, P))
    print(f"{name}: {len(list(out.glob('*.json')))} of {len(P)} pages judged in {time.time() - t0:.0f} s; 5-hour window {claude.first or 0:.0%} -> {claude.used:.0%}. {claude.stop and 'Stopped: ' + claude.stop}"); print("\n".join(failed))


def report():
    J = {}
    for d in sorted((HERE / "judged").iterdir()): J[d.name] = {r["key"]: r["serious"] for r in (json.loads(f.read_text()) for f in d.glob("*.json"))}
    bad = lambda s: any(q in CONTENT or q == "no answer" for q in s); lines = []
    for n, r in J.items():
        k = sum(map(bad, r.values())); lo, hi = o.interval(k, len(r)); print(f"{n:12} serious error on {k} of {len(r)} pages = {k / max(1, len(r)):.0%} (95%: {lo:.0%} to {hi:.0%});", {q: sum(q in s for s in r.values()) for q in (*CONTENT, "no answer")}, "| tables, words and numbers only:", sum(any(q in ("words", "numbers", "table_grid", "table_cells", "no answer") for q in s) for s in r.values()))
    if not {"opus", "untrained", "trained"} <= set(J): print("The verdict needs opus, untrained and trained."); return
    K = set(J["opus"]) & set(J["untrained"]) & set(J["trained"]); a, u, t = ({k: bad(J[n][k]) for k in K} for n in ("opus", "untrained", "trained")); A, U, T = (sum(x.values()) for x in (a, u, t))
    f, b = sum(u[k] and not t[k] for k in K), sum(t[k] and not u[k] for k in K); p = task.by_chance(f, b); gap = U - A; done = (U - T) / gap if gap > 0 else 1
    print(f"\n{len(K)} pages read by all three: Opus {A}, untrained 27B {U}, trained 27B {T}. Training fixed {f} and broke {b} pages (chance {p:.3f}); it closed {done:.0%} of the gap.")
    if len(K) < len(json.loads((HERE / "pages.json").read_text())): print("NOT ALL PAGES ARE JUDGED: this is not the verdict yet.")
    print("VERDICT:", verdict(len(K), A, U, T, p))


def verdict(n, A, U, T, p):
    if T <= A + .1 * n: return "close to Opus: at most 10 of 100 pages behind"
    if U - T >= (U - A) / 2 and p <= .05: return "promising: at least half of the gap is closed, beyond chance. More varied training pages are worth it"
    return "stop: the 27B stays behind"


if __name__ == "__main__": {"pages": pages, "judge": judge, "report": report}[sys.argv[1]](*sys.argv[2:])
