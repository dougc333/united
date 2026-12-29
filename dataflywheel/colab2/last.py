"""The last round, as fixed in plan.md.   python last.py WORK OUT MINUTES [MODEL NAME]

    w0   the page picture, the stored words and the draft; one try; the server forces correctly formed answers
    w0b  the same again: what differs is noise
    w1   w0 with the rules for every table and the spec file of the kind of table
    w2   w1, then the code checks and the spec check: what doesn't fit goes back, at most two times

Every answer is saved at once and finished pages are skipped. For test only totals are printed, and only after dev is complete.
"""
import base64, json, multiprocessing as mp, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import hard, rounds, task
import check_spec
SPECS, RULES, READING = [], "", {}
VERSIONS = {"w0": (False, 0), "w0b": (False, 0), "w1": (True, 0), "w2": (True, 2)}  # with rules and specs, corrections
text = {"type": "string"}
block = lambda kind, name, value: {"type": "object", "properties": {"type": {"const": kind}, name: value}, "required": ["type", name], "additionalProperties": False}
SCHEMA = {"type": "object", "properties": {"blocks": {"type": "array", "items": {"anyOf": [*(block(k, "text", text) for k in ("heading", "paragraph", "item", "footer")), block("table", "rows", {"type": "array", "items": {"type": "array", "items": text}})]}}}, "required": ["blocks"], "additionalProperties": False}


def talk(name, messages):
    body = {"model": name, "temperature": 0, "seed": 1, "max_tokens": rounds.MAX_TOKENS, "chat_template_kwargs": {"enable_thinking": False}, "messages": messages, "response_format": {"type": "json_schema", "json_schema": {"name": "page", "schema": SCHEMA}}}
    for attempt in (1, 2, 3):
        try:
            with urllib.request.urlopen(urllib.request.Request(rounds.URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=rounds.CALL_SECONDS) as r: v = json.load(r)
            return v["choices"][0]["message"]["content"] or "", v["choices"][0]["finish_reason"], v["usage"]["completion_tokens"]
        except urllib.error.HTTPError as e: return "", f"refused {e.code}: {e.read()[:200].decode(errors='ignore')}", 0
        except OSError as e:
            if isinstance(e, TimeoutError) or "timed out" in str(e): return "", "over 5 minutes", 0
            if attempt == 3: raise rounds.Down(str(e))
            time.sleep(10)


def load(folder):
    global RULES
    SPECS[:] = check_spec.load(folder); RULES = (folder / "all_tables.txt").read_text(); READING.update({s["table"]: s for s in SPECS})


def kinds(blocks):
    """Names of the specs whose tables are in these blocks."""
    out = []
    for b in blocks or []:
        if b["type"] == "table" and b["rows"]: out += [s["table"] for s, *_ in check_spec.sections(b["rows"], SPECS) if s["table"] not in out]
    return out[:2]


def spec_text(names): return "".join(f"\nThis page has a table of a known kind, {n}: {READING[n]['description']} {READING[n]['reading']}\n" for n in names)


def spec_faults(blocks):
    found, _ = check_spec.check_document([(1, f"b{i}", b["rows"]) for i, b in enumerate(blocks) if b["type"] == "table" and b["rows"]], SPECS)
    return [f"table {f['spec']}, row {f['row']}: {f['found']}" for f in found if f["level"] == "error"]


def read(p, v, name, work, checks):
    rules, corrections = v; told = kinds(p["draft"]) if rules else []
    pic = {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode((work / "pictures" / f"{p['file']}.jpg").read_bytes()).decode()}}
    msgs = [{"role": "system", "content": task.PROMPT + ("\n\n" + RULES if rules else "")}, {"role": "user", "content": [pic, {"type": "text", "text": (spec_text(told) + "\n" if told else "") + task.question(p["stored"], p["draft"])}]}]
    tries, tokens = [], 0
    for _ in range(1 + corrections):
        out, end, n = talk(name, msgs); tokens += n; blocks = task.parse(out)
        if blocks is None:
            if not tries: tries.append({"text": out, "end": end, "faults": None})
            break
        faults, new = [], []
        if corrections:
            if p["kind"] in ("table", "real"): faults += checks.submit(hard.one, (p["key"], str(work / "pdf" / f"{p['file']}.pdf"), blocks)).result(timeout=300)[1]["fail"]  # never where the stored words were spoiled: the PDF would give them away
            faults += spec_faults(blocks); new = [k for k in kinds(blocks) if k not in told]; told += new
            faults += [spec_text([k]).strip() for k in new]
        tries.append({"text": out, "end": end, "faults": faults})
        if not faults or len(tries) > 1 and out == tries[-2]["text"]: break
        msgs = msgs[:2] + [{"role": "assistant", "content": out}, {"role": "user", "content": rounds.AGAIN + "\n".join("- " + f[:600] for f in faults[:12])}]
    best = min(tries, key=lambda t: len(t["faults"]) if t["faults"] is not None else 99)
    return {"key": p["key"], "text": best["text"], "end": best["end"], "tries": len(tries), "out": tokens, "specs": told, "said": [t["faults"] for t in tries]}


def main(work, out, minutes, name=None):
    until = time.time() + 60 * minutes; out.mkdir(parents=True, exist_ok=True); load(work / "specs"); rounds.VERSIONS, rounds.read, rounds.AT_ONCE = VERSIONS, read, 32
    name = name or json.load(urllib.request.urlopen(rounds.URL + "/v1/models", timeout=20))["data"][0]["id"]
    sets = {s: [json.loads(l) for l in open(work / f"{s}.jsonl")] for s in ("dev_exact", "dev_hard", "test_exact")}; families = {p["key"]: p["family"] for v in sets.values() for p in v}; res = {"model": name, "points": []}
    with ProcessPoolExecutor(8, mp_context=mp.get_context("spawn")) as checks:
        def measure(v, s):
            t = time.time(); got = rounds.run(v, sets[s], out / f"{v}-{s}.jsonl", name, work, checks, until); parsed = {k: task.parse(g["text"]) for k, g in got.items()}
            wrong = {p["key"]: task.score(parsed[p["key"]], p["answer"])["wrong"] for p in sets[s]}; lo, hi = rounds.spread(wrong, families); n = sum(wrong.values())
            res["points"].append({"version": v, "set": s, "pages": len(wrong), "wrong": n, "low": lo, "high": hi, "unreadable": sum(b is None for b in parsed.values()), "tokens": sum(g["out"] for g in got.values())})
            print(f"{v:4}{s:11} {n:>3} of {len(wrong)} pages with a wrong table = {n / len(wrong):.1%} (95% range {lo:.0%} to {hi:.0%}); {res['points'][-1]['unreadable']} unreadable, {sum(g['end'] not in ('stop', 'length') for g in got.values())} failed calls; {(time.time() - t) / 60:.0f} min", flush=True); return wrong, got
        flips = lambda a, b: (sum(a[k] and not b[k] for k in a), sum(b[k] and not a[k] for k in a))
        dev = {v: measure(v, "dev_exact") for v in VERSIONS}; first, again = dev["w0"], dev["w0b"]
        res["same_answers"] = sum(first[1][k]["text"] == again[1][k]["text"] for k in first[1]); f, b = flips(first[0], again[0]); res["noise"] = [f, b]
        print(f"the same request twice: {res['same_answers']} of {len(first[1])} answers are identical; {f} pages fixed and {b} broken by chance alone", flush=True)
        base = (sum(first[0].values()) + sum(again[0].values())) / 2; best = min(("w1", "w2"), key=lambda v: sum(dev[v][0].values())); f, b = flips(first[0], dev[best][0]); n = sum(dev[best][0].values()); p = task.by_chance(f, b)
        res.update(best=best, baseline=base, fixed=f, broken=b, chance=p, success=bool(n <= base * 2 / 3 and p <= .05 and f - b > res["noise"][0] - res["noise"][1]))
        for v in ("w1", "w2"): q = flips(first[0], dev[v][0]); print(f"{v} against w0 on dev: {q[0]} pages fixed, {q[1]} broken")
        print(f"STOP RULE: baseline {base:.1f} wrong pages, {best} {n}: {(base - n) / max(1, base):.0%} fewer (needed: 33%), chance {p:.3f} (needed: at most 0.05). {'The round is a success on dev.' if res['success'] else 'Not reached: the flywheel stops.'}", flush=True)
        (out / "last.json").write_text(json.dumps(res, indent=1))
        for v in ("w0", "w1", "w2"):
            got = rounds.run(v, sets["dev_hard"], out / f"{v}-dev_hard.jsonl", name, work, checks, until)
            r = list(checks.map(hard.one, [(p["key"], str(work / "pdf" / f"{p['file']}.pdf"), task.parse(got[p["key"]]["text"])) for p in sets["dev_hard"]])); n = sum(not x["fail"] for _, x in r); res["points"].append({"version": v, "set": "dev_hard", "pages": len(r), "pass": n}); print(f"{v} real hard dev pages: {n} of {len(r)} pass the code checks", flush=True)
        a, b = measure("w0", "test_exact")[0], measure(best, "test_exact")[0]; res["test_flips"] = flips(a, b); res["test_chance"] = task.by_chance(*res["test_flips"]); print(f"test, {best} against w0: {res['test_flips'][0]} fixed, {res['test_flips'][1]} broken, chance {res['test_chance']:.3f}")
    (out / "last.json").write_text(json.dumps(res | {"finished": True}, indent=1)); chart(res, out / "last.png")


def chart(res, f):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4), dpi=160); vs = ["w0", res["best"]]
    for s, c, dx in (("dev_exact", "#257de0", -.05), ("test_exact", "#f47230", .05)):
        q = [next(x for x in res["points"] if x["version"] == v and x["set"] == s) for v in vs]; y = [100 * x["wrong"] / x["pages"] for x in q]
        ax.errorbar([i + dx for i in range(2)], y, [[max(0, v - 100 * x["low"]) for v, x in zip(y, q)], [max(0, 100 * x["high"] - v) for v, x in zip(y, q)]], color=c, marker="o", ms=8, lw=2, capsize=4, label=f"{s.split('_')[0]} ({q[0]['pages']} pages)")
        for i, v in enumerate(y): ax.annotate(f"{v:.0f}%", (i + dx, v), xytext=(-32 if dx < 0 else 10, 5), textcoords="offset points")
    ax.set_xticks((0, 1), ["w0\nbaseline", f"{res['best']}\nrules and specs" + (" and checks" if res["best"] == "w2" else "")]); ax.set_xlim(-.4, 1.4); ax.set_ylim(0); ax.set_ylabel("pages with a wrong table, %"); ax.legend(frameon=False); ax.spines[["top", "right"]].set_visible(False); fig.tight_layout(); fig.savefig(f)


if __name__ == "__main__": main(Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]), *sys.argv[4:5])
