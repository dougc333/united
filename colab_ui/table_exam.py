"""How well does the check find mistakes in tables? Plants one mistake in each of 60 pages with tables, adds 30 untouched pages, and has them checked.

    /Users/dc/geha/.venv/bin/python table_exam.py 1 [--look]      round 1, 2, ...: every round plants new mistakes. --look adds the second look at tables.

Pages: Opus results of the sets test and hard whose last check found no serious error. So the 30 untouched pages are pages the check has already passed
once, not pages a person confirmed. Results: judge/table-exam-<round>[-look].json. A mistake counts as caught if a serious remark points at the changed place.
"""
import argparse, collections, copy, json, random, re, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from lxml import html
import judge as J
from claude_fix import breaks, code_check, frozen
from load import tokens

HERE = Path(__file__).resolve().parent
KINDS = {"swapped values": 8, "column moved by a row": 8, "two rows merged": 7, "changed digit": 8, "lost row": 8, "doubled row": 7, "filled empty cell": 7, "lost merged cell": 7}
MARK = ("<<", "^^"); real = lambda c: bool(tokens(c or "")) and c not in MARK


def spots(rows, kind, rng):
    """One mistake of this kind in a table's rows: (new rows, the words of the changed place, what was done), or None."""
    R = copy.deepcopy(rows); n = len(R); w = max(map(len, R), default=0); short = lambda c: " ".join(c.split())[:120]
    if n < 3 or w < 2 or any(len(r) != w for r in R): return None
    free = [i for i in range(1, n) if not any(c in MARK for c in R[i]) and (i + 1 == n or "^^" not in R[i + 1])]; full = [i for i in free if sum(real(c) for c in R[i]) >= 2 and R.count(R[i]) == 1]
    if kind == "swapped values":
        c = [(i, j, k) for j in range(w) for i in range(1, n) for k in range(i + 1, min(n, i + 6)) if real(R[i][j]) and real(R[k][j]) and J.SQUASH(R[i][j]) != J.SQUASH(R[k][j]) and max(len(R[i][j]), len(R[k][j])) < 200 and (j or w < 2)]
        if not c: return None
        i, j, k = rng.choice(c); R[i][j], R[k][j] = R[k][j], R[i][j]; return R, [R[i][j], R[k][j], R[i][0], R[k][0]], f"column {j + 1}: {short(R[k][j])!r} and {short(R[i][j])!r} change places"
    if kind == "column moved by a row":
        c = []
        for j in range(1, w):
            for i in range(1, n - 2):
                run = [x[j] for x in R[i:i + 6] if x[j] not in MARK]; m = min(6, n - i)
                if len(run) == m >= 3 and sum(map(real, run)) >= 3 and len({J.SQUASH(x) for x in run}) >= 3 and max(map(len, run)) < 200: c.append((i, j, m))
        if not c: return None
        i, j, m = rng.choice(c); v = [R[i + x][j] for x in range(m)]
        for x in range(m): R[i + x][j] = v[x - 1]
        return R, v + [R[i + x][0] for x in range(m)], f"column {j + 1}, rows {i + 1} to {i + m} moved down by one"
    if kind == "two rows merged":
        c = [i for i in full if i + 1 in full]
        if not c: return None
        i = rng.choice(c); a, b = R[i], R.pop(i + 1); R[i] = [" ".join(x for x in (p, q) if x.strip()) for p, q in zip(a, b)]; return R, a + b, f"row {short(' | '.join(b))!r} joined to the one above"
    if kind == "changed digit":
        c = [(i, j, m) for i in range(1, n) for j in range(w) if R[i][j] not in MARK for m in re.finditer(r"\d", R[i][j])]
        if not c: return None
        i, j, m = rng.choice(c); old = R[i][j]; new = str((int(m[0]) + rng.randint(1, 9)) % 10); R[i][j] = old[:m.start()] + new + old[m.end():]
        return R, [old[max(0, m.start() - 25):m.end() + 25]], f"{old[max(0, m.start() - 12):m.end() + 8]!r} became {R[i][j][max(0, m.start() - 12):m.end() + 8]!r}"
    if kind in ("lost row", "doubled row"):
        if not full or n < 4: return None
        i = rng.choice(full); was = list(R[i])
        if kind == "lost row": R.pop(i)
        else: R.insert(i + 1, list(was))
        return R, was, f"row {short(' | '.join(was))!r}"
    if kind == "filled empty cell":
        c = [(i, j, k) for i in range(1, n) for j in range(1, w) if not R[i][j].strip() and sum(map(real, R[i])) for k in (i - 1, i + 1) if 0 < k < n and real(R[k][j]) and len(R[k][j]) < 120]
        if not c: return None
        i, j, k = rng.choice(c); R[i][j] = R[k][j]; return R, [R[i][j], *filter(real, rows[i])], f"empty cell, row {i + 1} column {j + 1}, filled with {short(R[i][j])!r}"
    c = [(i, j) for i in range(n) for j in range(w) if R[i][j] in MARK and not all(x == "<<" for x in R[i][1:])]  # a merged cell loses its second part
    if not c: return None
    i, j = rng.choice(c); mark = R[i][j]; a, b = i, j
    while R[a][b] in MARK and a >= 0 and b >= 0: a, b = (a, b - 1) if R[a][b] == "<<" else (a - 1, b)
    for y in range(n):
        for x in range(w):
            if R[y][x] == mark and (y == a and x > b and mark == "<<" and all(rows[y][q] == "<<" for q in range(b + 1, x + 1)) or x == b and y > a and mark == "^^" and all(rows[q][x] == "^^" for q in range(a + 1, y + 1))): R[y][x] = ""
    if R == rows: return None
    return R, [R[a][b], *filter(real, R[i])], f"{short(R[a][b])!r} no longer reaches over its other {'columns' if mark == '<<' else 'rows'}"


def main():
    a = argparse.ArgumentParser(); a.add_argument("round", type=int); a.add_argument("--look", action="store_true"); a.add_argument("--model", choices=("sonnet", "opus"), default="sonnet"); a.add_argument("--real", action="store_true", help="instead: the first tries in which Opus really made a serious error, three times each"); a.add_argument("--at-once", type=int, default=8); a.add_argument("--dry", action="store_true"); o = a.parse_args()
    sys.path.insert(0, str(frozen())); from page_html import page_html
    J.MODEL = {"sonnet": "claude-sonnet-5-6", "opus": "claude-opus-5-6"}[o.model]; tag = f"-{o.model}{'-look' if o.look else ''}"
    if o.real: return real_ones(tag, o)
    pool = {}
    for s in ("test", "hard"):
        idx = {f"{p['document']}/page-{p['page']:03d}": p for p in json.loads((HERE / f"data/{s}/index.json").read_text())["pages"]}
        for k, v in json.loads((HERE / f"claude/{s}/summary.json").read_text()).items():
            d = HERE / "claude" / s / k; B = json.loads((d / "blocks.json").read_text()); lang = json.loads((d / "check.json").read_text()).get("language", "en")
            if (o.round == 1 or lang == "en") and not v["final"] and v["group"] != "left out by dc" and any(b["type"] == "table" and len(b["rows"]) > 2 for b in B): pool[k] = (idx[k], B, lang)
    render = lambda k, B: html.document_fromstring(breaks(page_html(B, pool[k][0]["title"], pool[k][0]["page"], pool[k][2]))).find(".//article")
    rng = random.Random(1000 + o.round); order = sorted(pool); rng.shuffle(order); used = collections.Counter(); jobs = {}
    can = {}
    for kind in KINDS: can[kind] = [k for k in order if any(b["type"] == "table" and spots(b["rows"], kind, random.Random(1)) for b in pool[k][1])]
    for kind in sorted(KINDS, key=lambda x: len(can[x])):  # the rarest kind chooses first; a page takes part twice only if there is no other
        for _ in range(KINDS[kind]):
            for k in sorted(can[kind], key=lambda k: used[k]):
                if f"{kind}|{k}" in jobs: continue
                B = copy.deepcopy(pool[k][1]); ts = [b for b in B if b["type"] == "table"]; rng.shuffle(ts); hit = next(((b, x) for b in ts if (x := spots(b["rows"], kind, rng))), None)
                if hit: hit[0]["rows"] = hit[1][0]; used[k] += 1; jobs[f"{kind}|{k}"] = (k, B, {"kind": kind, "block": hit[0]["id"], "words": hit[1][1], "what": hit[1][2]}); break
    for k in sorted(order, key=lambda k: used[k])[:30]: jobs[f"untouched|{k}"] = (k, pool[k][1], {"kind": "untouched"})
    print(len(pool), "pages with tables;", {k: len(v) for k, v in can.items()}, "planted", sum(not j.startswith("untouched") for j in jobs), "on", len({v[0] for j, v in jobs.items() if not j.startswith("untouched")}), "pages; untouched", sum(j.startswith("untouched") for j in jobs), "of which also used for a mistake", sum(used[v[0]] > 0 for j, v in jobs.items() if j.startswith("untouched")))
    if o.dry:
        for j, v in jobs.items():
            if "what" in v[2]: print(j[:75], "|", v[2]["what"][:200])
        return
    out = HERE / f"judge/table-exam-{o.round}{tag}.json"; have = json.loads(out.read_text()) if out.exists() else {}; judge, lock, bad = J.Judge(), threading.Lock(), []
    def work(j):
        if j in have: return
        k, B, plan = jobs[j]
        try:
            art = render(k, B); v = J.one(judge, pool[k][0], art, **({"look": True} if o.look else {})); tokens_ = dict(judge.last.tokens); _, printed = J.pictures(pool[k][0]["rel_path"], pool[k][0]["page"])
            was, now = code_check(render(k, pool[k][1]), printed), code_check(art, printed)
            r = {"planted": plan, "issues": v["issues"], "tokens": tokens_, "code": now["usable"] and sorted(now["extra"] + now["missing"]) != sorted(was["extra"] + was["missing"])}
        except J.PlanUsed: return
        except Exception as e: bad.append(f"{j}: {type(e).__name__}: {str(e)[:200]}"); return
        with lock: have[j] = r; out.write_text(json.dumps(have, ensure_ascii=False, indent=1))
    with ThreadPoolExecutor(o.at_once) as ex: list(ex.map(work, jobs))
    for b in bad: print("failed", b)
    report(have); t = [r["tokens"] for r in have.values()]; print(J.MODEL, "tokens a page:", sum(x["in"] for x in t) // len(t), "in,", sum(x["out"] for x in t) // len(t), "out"); print(f"{judge.used:.0%} of the 5-hour allowance, {getattr(judge, 'week', 0):.0%} of the week's. {judge.stop}")


def real_ones(tag, o):
    out = HERE / f"judge/table-exam-real{tag}.json"; have = json.loads(out.read_text()) if out.exists() else {}; judge, lock, jobs = J.Judge(), threading.Lock(), []
    for s in ("test", "hard"):
        idx = {f"{p['document']}/page-{p['page']:03d}": p for p in json.loads((HERE / f"data/{s}/index.json").read_text())["pages"]}
        for k, v in json.loads((HERE / f"claude/{s}/summary.json").read_text()).items():
            if v["first"] and v["group"] != "left out by dc":
                t = json.loads((HERE / "claude" / s / k / "try-1.json").read_text())
                if o.look and t["language"] != "en": continue
                jobs += [(f"{k}|{n}", idx[k], t) for n in range(3)]
    def work(j):
        if j[0] in have: return
        try: v = J.one(judge, j[1], html.document_fromstring(breaks(j[2]["html"])).find(".//article"), **({"look": True} if o.look else {}))
        except J.PlanUsed: return
        with lock: have[j[0]] = {"known": [i["why"] for i in j[2]["judge"]["issues"] if i.get("serious")], "issues": v["issues"]}; out.write_text(json.dumps(have, ensure_ascii=False, indent=1))
    with ThreadPoolExecutor(o.at_once) as ex: list(ex.map(work, jobs))
    for k in dict.fromkeys(j.split("|")[0] for j in have):
        R = [have[f"{k}|{n}"] for n in range(3) if f"{k}|{n}" in have]; print(k[:60], "| known:", R[0]["known"][0][:110])
        for r in R: print("     ", [("SERIOUS" if i.get("serious") else "small", i["question"], i["why"][:120]) for i in r["issues"] if i["check"] != "false"])


def points(i, plan):
    W = {t.lower() for w in plan["words"] for t in tokens(w)}; q = {t.lower() for t in tokens(" ".join((i["printed"], i["shown"], i["why"])))}; own = {t.lower() for t in tokens(i["printed"] + " " + i["shown"])}
    return i["check"] != "false" and (len(own & W) >= max(1, 0.5 * min(len(own), len(W))) or i["block"] == plan["block"] and bool(q & W))


def report(have):
    tot = collections.defaultdict(collections.Counter); alarms = []
    for j, r in have.items():
        kind = r["planted"]["kind"]; I = [i for i in r["issues"] if i["check"] != "false"]
        if kind == "untouched":
            if any(i.get("serious") for i in I): alarms.append((j, [f"{i['question']}: {i['why']} [{i['printed'][:60]} / {i['shown'][:60]}]" for i in I if i.get("serious")]))
            continue
        at = [i for i in I if points(i, r["planted"])]; res = "caught" if any(i.get("serious") for i in at) else "rated small" if at else "missed"
        tot[kind][res] += 1; tot[kind]["code"] += bool(r["code"]); tot[kind]["either"] += res == "caught" or bool(r["code"])
        if res != "caught": print(f"  {res}: {j[:70]} | {r['planted']['what'][:150]} | code {'sees it' if r['code'] else 'does not'} | other remarks: {[(i['serious'], i['question'], i['why'][:110]) for i in I]}")
    s = collections.Counter()
    for k, c in tot.items(): s.update(c); print(f"{k:24} {dict(c)}")
    n = sum(s[x] for x in ("caught", "rated small", "missed")); print(f"ALL {n}: caught {s['caught']}, rated small {s['rated small']}, missed {s['missed']}; code alone {s['code']}; check or code {s['either']}")
    print(f"untouched {sum(r['planted']['kind'] == 'untouched' for r in have.values())}: false alarms {len(alarms)}"); [print("  alarm:", *a) for a in alarms]


if __name__ == "__main__": main()
