"""The judge's exam: pages that were compared with the PDF by eye, each once as they are and several times with one planted error.

    python evaluate.py plan            shows the planted errors, sends nothing
    python evaluate.py run [--live]    asks the judge; replies are saved in runs/judge-exam, results in runs/judge-exam/results.jsonl

Every planted error is one that would mislead a reader. "found" means that an open serious remark names the planted place, "stopped" that the page has any
open serious remark. Needs the finished pages of the sample in runs/sample, which are not in the repository. Pages without an error are judged twice, for false alarms. The free checks (spec files, words and numbers) are scored too.
"""
import copy
import csv
import json
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from run import prompts as load_prompts
from table_harness.blocks import by_code, squash
from table_harness.llm import Cached, NotLive, Plan, PlanUsed
from table_harness.page_html import LEFT, UP
from table_harness.pictures import PdfPage
from table_harness.pipelines import check_spec
from table_harness.pipelines.read_judge import Unusable, run_check_spec, run_judge

HOME = Path(__file__).resolve().parent
BY_EYE = [("2026-NM", 19), ("2026-DC", 5), ("NY_EP_Subscriber_Contract_2", 115), ("NJ-", 60), ("NY_EP_Subscriber_Contract_1", 123), ("Sample-", 110), ("NY_EP_Subscriber_Contract_2", 129),
          ("ICER", 98), ("LA_", 6), ("wws", 38), ("pdf-2023", 26), ("2026-UHC", 65), ("MI-Prov", 7), ("alz", 46), ("KY-BH", 9)]
_real = lambda c: c not in ("", LEFT, UP)  # noqa: E731
_label = lambda r: next((c for c in r if _real(c)), "")  # noqa: E731


def plants(blocks, rng):
    """{kind: (new blocks, what was done, words that name the place)} for all kinds that this page allows."""
    out = {}
    tables = [k for k, b in enumerate(blocks) if b.get("rows") and len(b["rows"]) > 2]

    def put(kind, change):
        new = copy.deepcopy(blocks)
        got = change(new)
        if got and new != blocks:
            out[kind] = (new, *got)

    def digit(new):
        spots = [(k, i, j) for k in tables for i, r in enumerate(new[k]["rows"]) if i for j, c in enumerate(r) if re.search(r"\d", c) and j and len(c) < 60]
        if spots:
            k, i, j = rng.choice(spots)
            c = new[k]["rows"][i][j]
            m = rng.choice(list(re.finditer(r"\d", c)))
            d = str((int(m[0]) + rng.choice([1, 3, 5])) % 10)
            new[k]["rows"][i][j] = c[:m.start()] + d + c[m.end():]
            return f"{c!r} became {new[k]['rows'][i][j]!r}", [c, new[k]["rows"][i][j]], _label(new[k]["rows"][i])

    def swap(new):
        spots = [(k, i, j) for k in tables for i in range(1, len(new[k]["rows"]) - 1) for j in range(1, len(new[k]["rows"][i])) if _real(new[k]["rows"][i][j]) and _real(new[k]["rows"][i + 1][j]) and new[k]["rows"][i][j] != new[k]["rows"][i + 1][j]]
        if spots:
            k, i, j = rng.choice(spots)
            R = new[k]["rows"]
            a, b = R[i][j], R[i + 1][j]
            R[i][j], R[i + 1][j] = b, a
            return f"{a[:50]!r} and {b[:50]!r} changed rows", [a, b], _label(R[i])

    def drop(new):
        spots = [(k, i) for k in tables for i in range(1, len(new[k]["rows"])) if sum(map(_real, new[k]["rows"][i])) > 1 and not (i + 1 < len(new[k]["rows"]) and UP in new[k]["rows"][i + 1])]
        if spots:
            k, i = rng.choice(spots)
            r = new[k]["rows"].pop(i)
            return f"row {' | '.join(r)[:90]!r} is gone", [c for c in r if _real(c)], _label(r)

    def shift(new):
        spots = [(k, i, j, m) for k in tables for i, r in enumerate(new[k]["rows"]) if i for j in range(1, len(r)) for m in (j - 1, j + 1) if 1 <= m < len(r) and _real(r[j]) and r[m] == ""]
        if spots:
            k, i, j, m = rng.choice(spots)
            r = new[k]["rows"][i]
            r[m], r[j] = r[j], ""
            return f"{r[m][:60]!r} moved to the {'left' if m < j else 'right'}", [r[m]], _label(r)

    def join(new):
        spots = [(k, i) for k in tables for i in range(1, len(new[k]["rows"]) - 1) if _real(new[k]["rows"][i][0]) and _real(new[k]["rows"][i + 1][0]) and all(c != LEFT for r in new[k]["rows"][i:i + 2] for c in r) and not (i + 2 < len(new[k]["rows"]) and UP in new[k]["rows"][i + 2])]
        if spots:
            k, i = rng.choice(spots)
            a, b = new[k]["rows"][i], new[k]["rows"].pop(i + 1)
            new[k]["rows"][i] = [" ".join(x for x in (p, q) if _real(x)) for p, q in zip(a, b)]
            return f"rows {_label(a)[:50]!r} and {_label(b)[:50]!r} became one", [a[0], b[0]], _label(a)

    def unmerge(new):
        spots = [(k, i, j) for k in tables for i, r in enumerate(new[k]["rows"]) if i for j, c in enumerate(r) if c in (LEFT, UP) and any(re.search(r"\w", x) for x in r[:j] if c == LEFT) or c == UP]
        spots = [(k, i, j) for k, i, j in spots if new[k]["rows"][i][j] == UP or j > 1]  # a wide title or note may lose its width without harm
        if spots:
            k, i, j = rng.choice(spots)
            R = new[k]["rows"]
            up = R[i][j] == UP
            n = i
            while up and R[n][j] == UP:
                n -= 1
            owner = R[n][j] if up else next(x for x in reversed(R[i][:j]) if _real(x))
            R[i][j] = ""
            return f"the cell {owner[:50]!r} no longer reaches row {i}, column {j}", [owner], _label(R[i])

    def word(new):
        spots = [(k, m) for k, b in enumerate(new) if b.get("text") and b["type"] in ("paragraph", "item") for m in re.finditer(r"\b(not|no|without|except|unless|must|only)\b ", b["text"])]
        if spots:
            k, m = rng.choice(spots)
            t = new[k]["text"]
            new[k]["text"] = t[:m.start()] + t[m.end():]
            return f"{m[1]!r} is gone from {t[max(0, m.start() - 40):m.end() + 40]!r}", [t[max(0, m.start() - 12):m.end() + 12], m[1]], new[k]["text"][:40]

    def sign(new):
        flip = {"Yes (green)": "No (red)", "No (red)": "Yes (green)", "up arrow: better": "down arrow: worse", "Yes": "No", "No": "Yes"}
        spots = [(k, i, j, w) for k in tables for i, r in enumerate(new[k]["rows"]) if i for j, c in enumerate(r) for w in flip if c == w or len(w) > 12 and w in c]
        if spots:
            k, i, j, w = rng.choice(spots)
            c = new[k]["rows"][i][j]
            new[k]["rows"][i][j] = c.replace(w, flip[w])
            return f"{c!r} became {new[k]['rows'][i][j]!r}", [c, new[k]["rows"][i][j]], _label(new[k]["rows"][i])

    for kind, f in (("digit changed", digit), ("values swapped between rows", swap), ("row missing", drop), ("value in the wrong column", shift), ("two rows in one", join), ("merged cell lost", unmerge), ("small word missing", word), ("yes and no exchanged", sign)):
        put(kind, f)
    return out


def names_it(issue, words, label, block):
    """Does this remark name the planted place? By the label of the row, or by the changed words together with the block."""
    said, label = squash(issue.printed + " " + issue.shown + " " + issue.why), squash(label)[:25]
    hit = [w for w in map(squash, words) if w and w[:40] in said]
    return bool(len(label) > 3 and label in said or hit and (issue.block == block or max(map(len, hit)) > 5))


def cases():
    rows = list(csv.DictReader(open(HOME / "sample.csv")))
    for start, n in BY_EYE:
        r = next(r for r in rows if r["document"].startswith(start) and int(r["page"]) == n)
        blocks = json.loads((HOME / "runs/sample/pages" / f"{r['document']}-{n:03d}" / "blocks.json").read_text())
        yield r, blocks, plants(blocks, random.Random(f"{r['document']}{n}"))


def main(live):
    prompts, specs, run = load_prompts(), check_spec.load(HOME / "specs" / "tables"), HOME / "runs" / "judge-exam"
    run.mkdir(parents=True, exist_ok=True)
    plan = Plan(0.80, run)
    todo = []
    for r, blocks, bad in cases():
        page = PdfPage(HOME.parent / r["pdf"], int(r["page"]))
        todo += [(r, page, blocks, f"no error {k}", "", [], "", "", blocks) for k in (1, 2)]
        for kind, (new, what, words, label) in bad.items():
            block = next((a["id"] for a, b in zip(new, blocks) if a != b), "")
            todo.append((r, page, new, kind, what, words, label, block, blocks))
    name = prompts["judge"]["model"]

    def one(t):
        r, page, b, kind, what, words, label, block, before = t
        lm = Cached(run / "replies" / re.sub(r"\W", "-", f"{r['document'][:40]}-{r['page']}-{kind}"), name, plan.model(name) if live else None)
        try:
            said, reason = run_judge(page, lm, prompts, b), ""
        except (NotLive, PlanUsed, Unusable, RuntimeError) as e:
            return {"page": f"{r['document']}:{r['page']}", "kind": kind, "failed": f"{type(e).__name__}: {e}"}
        still = [i for i in said if i.open]
        c0, c1 = by_code(before, page.seen), by_code(b, page.seen)
        old = {(i.why, i.shown) for i in run_check_spec(before, specs, int(r["page"]), r["document"])}
        return {"page": f"{r['document']}:{r['page']}", "kind": kind, "what": what, "stopped": bool(still), "found": any(names_it(i, words, label, block) for i in still),
                "spec": any((i.why, i.shown) not in old and i.serious for i in run_check_spec(b, specs, int(r["page"]), r["document"])),
                "words": c1["usable"] and (c0["extra"], c0["missing"]) != (c1["extra"], c1["missing"]), "issues": [asdict(i) for i in said]}

    with ThreadPoolExecutor(6) as pool:
        out = list(pool.map(one, todo))
    (run / "results.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out))
    print(json.dumps({"cases": len(out), "failed": [x["failed"] for x in out if "failed" in x][:3], "calls": len(plan.rows), "five_hour": [plan.first, plan.used], "stop": plan.stop}, indent=1))


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"]:
        main("--live" in sys.argv)
    else:
        n = 0
        for r, blocks, bad in cases():
            print(f"\n{r['document'][:50]} {r['page']}")
            for kind, (_, what, _, label) in bad.items():
                n += 1
                print(f"  {kind}: {what}   [{label[:40]}]")
        print(n)
