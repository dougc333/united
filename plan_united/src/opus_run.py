"""The hard pages on the Claude plan: Opus reads, Sonnet judges, code checks, one correction. Never an API key.

    python opus_run.py draw 100            -> planning/opus_sample.csv: random hard English pages, copies read once
    python opus_run.py run LIST.csv        reads every page of the list (finished tries are kept, so it can be stopped and started)
    python opus_run.py report LIST.csv

Prompts, models and settings are english_run.json, a copy of united/colab_ui/final (tested there on 72 pages). Results: out_opus/<document>/page-001/
{try-1.json, try-2.json, page.html, blocks.json, check.json} and out_opus/run.db. Nothing goes into out_batch2 from here.

A page is corrected once if the judge finds a serious error (every table_cells remark is one), or code finds a number that differs, a title taken
for a table's heading row, or printed words that are missing. What is still wrong after that goes to a person.
"""
import base64
import collections
import csv
import datetime
import hashlib
import json
import math
import os
import random
import re
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from config import HOME, PDFS
from page_html import LEFT, UP, page_html
from read_hard import by_code, finish, look_up, numbers, parse, plain, tokens

_FILE = Path(__file__).with_name("english_run.json").read_bytes()
RUN, PROMPTS = json.loads(_FILE), hashlib.sha256(_FILE).hexdigest()[:12]
OUT, SAMPLE = HOME / "out_opus", HOME / "planning/opus_sample.csv"
READ_ALREADY = [Path("/Users/dc/united/colab_ui/claude") / s / "pages.json" for s in ("hard", "test")]  # read only
STOP_AT = RUN["settings"]["stop_at_share_of_plan"]
QUESTIONS = ("words", "numbers", "complete", "order", "levels", "table_grid", "table_cells")

PICTURES = """import json, sys, pymupdf
sys.path.insert(0, sys.argv[4])
from read_pymupdf import hidden
d = pymupdf.open(sys.argv[1]); d.select([int(sys.argv[2]) - 1]); p = d[0]; p.remove_rotation() if p.rotation else 0; r = p.rect
p.get_pixmap(dpi=min(110, int(1200 * 72 / max(r.width, r.height)))).save(sys.argv[3] + "/0.png")
z = min(200, int(1560 * 72 / max(r.width, r.height * .54)))
for i, (a, b) in enumerate(((0, .54), (.46, 1)), 1): p.get_pixmap(dpi=z, clip=pymupdf.Rect(r.x0, r.y0 + r.height * a, r.x1, r.y0 + r.height * b)).save(f"{sys.argv[3]}/{i}.png")
seen = [w for w in p.get_text("words") if r.contains(((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)) and not any(h[0] <= (w[0] + w[2]) / 2 <= h[2] and h[1] <= (w[1] + w[3]) / 2 <= h[3] for h in hidden(p))]
print(json.dumps({"text": p.get_text(), "seen": " ".join(w[4] for w in seen), "size": [r.width, r.height]}))"""


class PlanUsed(Exception):
    pass


def pictures(rel, page):
    """The three pictures that were tested, the stored text, and the part of it that can be seen. In a process of its own: PyMuPDF is not safe in threads."""
    with tempfile.TemporaryDirectory() as t:
        r = subprocess.run([sys.executable, "-c", PICTURES, str(PDFS.parent / rel), str(page), t, str(Path(__file__).parent)], capture_output=True, text=True, check=True)
        return [base64.b64encode((Path(t) / f"{i}.png").read_bytes()).decode() for i in range(3)], json.loads(r.stdout.strip().splitlines()[-1])


class Claude:
    def __init__(self):
        self.stop, self.used, self.week, self.first, self.cwd = "", 0.0, 0.0, None, tempfile.mkdtemp()

    def talk(self, images, text_part, who, good, names=("The page:", "Upper part:", "Lower part:")):
        """One new conversation. Returns (checked JSON, tokens)."""
        if self.stop:
            raise PlanUsed(self.stop)
        pic = lambda b: {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b}}  # noqa: E731
        say = lambda s: {"type": "text", "text": s}  # noqa: E731
        content = [x for t, b in zip(names, images) for x in (say(t), pic(b))] + [say(text_part)]
        env = {k: os.environ[k] for k in ("HOME", "PATH", "USER") if k in os.environ} | {"TERM": "dumb"}  # no API key: the Claude login is used
        spent, why, answered = {"in": 0, "out": 0}, "", set()
        for attempt in range(3):
            r = subprocess.run(["claude", "-p", "--model", RUN[who]["model"], "--tools", "", "--safe-mode", "--strict-mcp-config", "--no-session-persistence", "--system-prompt", RUN[who]["system"],
                                "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"], input=json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n",
                               capture_output=True, text=True, env=env, cwd=self.cwd, timeout=900)
            text, why = "", r.stderr[-300:]
            for line in r.stdout.splitlines():
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("type") == "system" and e.get("apiKeySource", "none") != "none":
                    self.stop = "an API key would have been used"
                    raise PlanUsed(self.stop)
                if e.get("type") == "rate_limit_event":
                    i = e["rate_limit_info"]
                    w = i.get("unifiedWindows") or {}
                    now = (w.get("five_hour") or {}).get("utilization") or 0
                    self.first = now if self.first is None else self.first
                    self.used, self.week = max(self.used, now), max(self.week, (w.get("seven_day") or {}).get("utilization") or 0)
                    if self.used >= STOP_AT or self.week >= STOP_AT or i.get("status") == "rejected":
                        self.stop = f"{self.used:.0%} of the 5-hour allowance and {self.week:.0%} of the week's is used"
                if e.get("type") == "assistant" and (e.get("message") or {}).get("model"):
                    answered.add(e["message"]["model"])
                if e.get("type") == "result":
                    u = e.get("usage") or {}
                    spent["out"] += u.get("output_tokens") or 0
                    spent["in"] += sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                    text = e.get("result") or ""
                    why = text[:300] if e.get("is_error") else why
            v = parse(text)
            try:
                if v and good(v):
                    return v, {**spent, "asked": RUN[who]["model"], "answered": sorted(answered), "prompts": PROMPTS, "at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
            except (KeyError, TypeError):
                pass
            if self.stop:
                raise PlanUsed(self.stop)
            time.sleep(3 * (attempt + 1))
        raise RuntimeError(f"no usable answer: {why}")


def boxed(raw, blocks, picture, page):
    """The boxes the reader gave, from pixels of the first picture to points of the page."""
    kept = [b for b in raw if isinstance(b, dict) and b.get("type") in ("heading", "paragraph", "item", "table", "footer") and (b.get("rows") if b["type"] == "table" else str(b.get("text") or "").strip())]
    if len(kept) == len(blocks):
        for b, new in zip(kept, blocks):
            x = b.get("box")
            if isinstance(x, list) and len(x) == 4 and all(isinstance(v, (int, float)) for v in x) and x[2] > x[0] and x[3] > x[1] and x[2] <= picture[0] * 1.03 and x[3] <= picture[1] * 1.03:
                new["box"] = [round(min(max(v, 0), picture[i % 2]) * page[i % 2] / picture[i % 2], 1) for i, v in enumerate(x)]
    return blocks


def title_as_heading(blocks):
    """Tables whose first row is one text over all columns while the next row names the columns."""
    out = []
    for b in blocks:
        rows = b.get("rows") or []
        real = [[c for c in r if c not in ("", LEFT, UP)] for r in rows[:2]]
        if len(rows) >= 3 and len(rows[0]) >= 2 and len(real[0]) == 1 and len(real[1]) >= max(2, 0.6 * len(rows[1])) and all(len(c) <= 60 and not re.search(r"\$\s?\d|\d\s?%", c) for c in real[1]):
            out.append((b["id"], real[0][0][:120], " | ".join(real[1])[:120]))
    return out


def by_all_codes(blocks, stored):
    c = by_code(blocks, stored["seen"])
    c["title_as_heading"] = title_as_heading(blocks)
    c["words_missing"] = [w for w in c["missing"] if len(w) > 2 and not any(x.isdigit() for x in w)]
    return c


def really_missing(c):
    """Words the PDF stores with a damaged joined letter ("dysfunc\u0275on", "atruby") are there if the blocks have the whole word."""
    whole = lambda w: any(re.fullmatch(re.sub("[\u0275\ufffd]", ".{1,3}", re.sub(r"([^\w\s])", r"\\\1", w)), e) or len(w) > 4 and len(e) == len(w) + 1 and any(e[:i] + e[i + 1:] == w for i in range(len(e))) for e in c["extra"])  # noqa: E731
    return [w for w in c["words_missing"] if not whole(w)]


def problems(t):
    """(serious remarks of the judge, what code found)"""
    said = [i for i in t["judge"]["issues"] if i["serious"] and i["check"] != "false"]
    c = t["code"]
    gone = really_missing(c)
    code = [f"in the stored words but not in your blocks: {', '.join(gone[:40])}"] if len(gone) >= 3 else []
    odd = numbers(c["extra"]) + numbers(c["missing"])
    code += [f"numbers that differ from the stored words: {', '.join(odd[:40])}"] if odd else []
    code += [f"the first row of table {i} ({a!r}) looks like a title or note above the row that names the columns ({b!r})" for i, a, b in c["title_as_heading"]]
    return said, code


def one(claude, rel, page, folder, title):
    """Reads one page to the end. Returns nothing; every try is saved as soon as it is there."""
    tries = [json.loads(f.read_text()) for f in sorted(folder.glob("try-*.json"))]
    folder.mkdir(parents=True, exist_ok=True)
    images = stored = None
    save = lambda n, t: (folder / f"try-{n}.json").write_text(json.dumps(t, ensure_ascii=False, indent=1))  # noqa: E731
    while True:
        last = tries[-1] if tries else None
        if last and "judge" in last and (len(tries) > 1 or not any(problems(last))):
            return
        if images is None:
            images, stored = pictures(rel, page)
            head = base64.b64decode(images[0][:64])
            size = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
        if last and "judge" not in last:
            t0 = time.time()
            v, spent = claude.talk(images, "The HTML:\n" + plain(last["blocks"]), "judge", lambda v: set(v["answers"]) >= set(QUESTIONS) and isinstance(v["issues"], list))
            v["issues"] = [{**i, **{k: re.sub(r"</?[a-z][^<>]*>", " ", str(i.get(k) or "")).strip() for k in ("printed", "shown", "why", "block")}} for i in v["issues"] if isinstance(i, dict) and i.get("question") in QUESTIONS]
            for i in v["issues"]:
                i["check"] = look_up(i, last["blocks"], stored["text"])
                i["serious"] = bool(i.get("serious")) or i["question"] in RUN["judge"]["always_serious"]
            last.update(judge=v, judge_tokens=spent, judge_seconds=round(time.time() - t0))
            save(len(tries), last)
            continue
        ask = f"The first picture is {size[0]} x {size[1]} pixels.\n\nWords stored in the PDF:\n{stored['text']}\n\n"
        if last:
            said, code = problems(last)
            notes = [f"- {i['why']} Printed: {i['printed']!r}. Shown: {i['shown']!r}" for i in last["judge"]["issues"] if i["check"] != "false"] + [f"- {c}" for c in code]
            ask += f"Your earlier blocks:\n{json.dumps(last['raw'], ensure_ascii=False)}\n\nA reviewer and a word check remarked the following. They can be mistaken: look at the pictures for each one, and change only what the pictures show to be wrong. Return the whole page again.\n" + "\n".join(notes)
        else:
            ask += "First draft:\n" + plain(json.loads((HOME / "out_batch2" / folder.parent.name / folder.name / "blocks.json").read_text()))
        t0 = time.time()
        v, spent = claude.talk(images, ask, "reader", lambda v: isinstance(v["blocks"], list) and v["blocks"])
        blocks = boxed(v["blocks"], finish(v["blocks"]), size, stored["size"])
        tries.append({"raw": v["blocks"], "blocks": blocks, "language": str(v.get("language") or "en")[:2], "kind": "correction" if last else "first try", "model": (spent["answered"] or [RUN["reader"]["model"]])[0], "seconds": round(time.time() - t0), "tokens": spent, "code": by_all_codes(blocks, stored)})
        save(len(tries), tries[-1])


def result(folder, title, page):
    """The best try becomes the page. (status, tries, best) or None."""
    tries = [t for t in (json.loads(f.read_text()) for f in sorted(folder.glob("try-*.json"))) if "judge" in t]
    if not tries or len(tries) == 1 and any(problems(tries[0])):
        return None
    # what the judge sees in the picture decides; numbers that differ only from the stored text are noted, not counted
    rank = lambda i: (len(problems(tries[i])[0]), len(tries[i]["code"]["title_as_heading"]) + (len(really_missing(tries[i]["code"])) >= 3), -i)  # noqa: E731
    i = min(range(len(tries)), key=rank)
    t = tries[i]
    open_ = rank(i)[0] > 0 or len(really_missing(t["code"])) >= 3
    status = "needs a person" if open_ else "clean" if i == 0 else "fixed"
    (folder / "blocks.json").write_text(json.dumps(t["blocks"], ensure_ascii=False))
    (folder / "page.html").write_text(page_html(t["blocks"], title, page, t["language"]), encoding="utf-8")
    (folder / "check.json").write_text(json.dumps({"status": status, "reader": t["model"], "judge_model": RUN["judge"]["model"], "code": t["code"], "judge": t["judge"]}, ensure_ascii=False))
    return status, tries, i


def pages_of(file):
    ids = {(r, p): d for d, p, r in sqlite3.connect(f"file:{HOME / 'out_batch2/run.db'}?mode=ro", uri=True).execute("select document,page,rel_path from pages")}
    return [{**r, "page": int(r["page"]), "folder": OUT / ids[r["rel_path"], int(r["page"])] / f"page-{int(r['page']):03d}"} for r in csv.DictReader(open(file, encoding="utf-8-sig"))]


def pool():
    """Hard English pages that need a reading of their own, address lists aside, without the pages the instructions were written with."""
    read = {k for f in READ_ALREADY if f.exists() for k in json.loads(f.read_text())}
    ids = {(r, str(p)): d for d, p, r in sqlite3.connect(f"file:{HOME / 'out_batch2/run.db'}?mode=ro", uri=True).execute("select document,page,rel_path from pages")}
    rows = [r for r in csv.DictReader(open(HOME / "planning/hard_pages.csv", encoding="utf-8-sig")) if r["go"] == "yes" and r["copy"] in ("different", "parts")]
    rows = [r for r in rows if f"{ids[r['rel_path'], r['page']]}/page-{int(r['page']):03d}" not in read]
    return [r for r in rows if not list((OUT / ids[r["rel_path"], r["page"]] / f"page-{int(r['page']):03d}").glob("try-*.json"))]


def interval(k, n):
    """95% Wilson interval."""
    if not n:
        return 0, 1
    p, z = k / n, 1.96
    m, h = p + z * z / 2 / n, z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n)
    return (m - h) / (1 + z * z / n), (m + h) / (1 + z * z / n)


def table_kinds(row, blocks, kinds):
    """What sort of table page this is: the kind of document, and what makes its tables hard."""
    t = [b["rows"] for b in blocks if b["type"] == "table"]
    out = ["document: " + kinds.get(row["rel_path"], "other")]
    if not t:
        return out + ["no table after reading"]
    out += ["merged cells" if any(c in (LEFT, UP) for r in t for x in r for c in x) else "no merged cells"]
    out += ["long, over 25 rows"] if max(map(len, t)) > 25 else []
    out += ["wide, over 6 columns"] if max(len(r[0]) for r in t) > 6 else []
    out += ["several tables"] if len(t) > 1 else []
    return out


def report(*files):
    rows, st, lines = [r for f in files for r in pages_of(f)], collections.Counter(), []
    kinds = {l.rstrip("\n").split("\t")[3]: l.split("\t")[0] for l in open(HOME / "planning/batch2_kinds.tsv")}
    tables = collections.defaultdict(lambda: [0, 0, 0, 0])
    first_bad = final_bad = done = 0
    per = collections.defaultdict(lambda: [0, 0, 0])
    tok, secs, OUT_ROWS, CALLS = collections.Counter(), [], [], []
    for r in rows:
        got = result(r["folder"], Path(r["rel_path"]).stem, r["page"])
        if not got:
            st["not finished"] += 1
            continue
        status, tries, i = got
        done += 1
        st[status] += 1
        a, b = bool(problems(tries[0])[0]), bool(problems(tries[i])[0])
        first_bad += a
        final_bad += b
        for k, v in enumerate((1, a, status == "needs a person")):
            per[r["type"]][k] += v
        if r["type"] == "table":
            for k in table_kinds(r, tries[i]["blocks"], kinds):
                for n, v in enumerate((1, a, b, status == "needs a person")):
                    tables[k][n] += v
        for t in tries:
            for who, u in (("reader", t["tokens"]), ("judge", t["judge_tokens"])):
                tok[who, "in"] += u["in"]
                tok[who, "out"] += u["out"]
                tok[who, "calls"] += 1
        for n, t in enumerate(tries, 1):
            for who, u in (("reader", t["tokens"]), ("judge", t["judge_tokens"])):
                CALLS.append((r["folder"].parent.name, r["page"], n, t["kind"], who, u["asked"], ",".join(u["answered"]), u["prompts"], u["at"], u["in"], u["out"]))
        secs.append(sum(t["seconds"] + t["judge_seconds"] for t in tries))
        OUT_ROWS.append((r["folder"].parent.name, r["page"], r["rel_path"], status, "claude", len(tries), len(tokens(" ".join(x["text"] for x in tries[i]["blocks"]))), a, b, secs[-1]))
        if a or status == "needs a person":
            lines.append(f"{status} | {r['folder'].parent.name[:48]} {r['page']} | {r['type']} | first: " + "; ".join(f"{x['question']}: {x['why'][:110]}" for x in problems(tries[0])[0])[:260] + (" || now: " + "; ".join([x["why"][:110] for x in problems(tries[i])[0]] + [c[:140] for c in problems(tries[i])[1]]) if status == "needs a person" else ""))
    db = sqlite3.connect(OUT / "run.db")
    db.execute("create table if not exists pages(document,page,rel_path,status,reader,rounds,words,first_serious,final_serious,seconds,primary key(document,page))")
    db.executemany("insert or replace into pages values(?,?,?,?,?,?,?,?,?,?)", OUT_ROWS)
    db.execute("create table if not exists calls(document,page,try,kind,role,model_asked,model_answered,prompts,at,tokens_in,tokens_out,primary key(document,page,try,role))")
    db.executemany("insert or replace into calls values(?,?,?,?,?,?,?,?,?,?,?)", CALLS)
    db.commit()
    print("models that answered:", dict(collections.Counter((c[4], c[6]) for c in CALLS)))
    print(done, "of", len(rows), "pages;", dict(st))
    for name, k in (("first try", first_bad), ("after correction", final_bad)):
        print(f"serious errors, {name}: {k} pages = {k / max(1, done):.1%} (95%: {interval(k, done)[0]:.1%} to {interval(k, done)[1]:.1%})")
    print("by type [pages, first try serious, needs a person]:", {k: v for k, v in per.items()})
    print("table pages [pages, first try serious, after correction serious, needs a person]:")
    for k, v in sorted(tables.items(), key=lambda x: -x[1][0]):
        print("   ", k, v)
    print("tokens:", {" ".join(k): v for k, v in tok.items()}, "| seconds a page, median:", statistics.median(secs) if secs else None)
    print("\n".join(lines))


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "draw":
        rows = pool()
        random.Random(20261225).shuffle(rows)
        into = Path(sys.argv[3]) if len(sys.argv) > 3 else SAMPLE
        if into.exists():
            raise SystemExit(f"{into} exists already")
        with open(into, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, rows[0])
            w.writeheader()
            w.writerows(rows[:int(sys.argv[2])])
        print(len(rows), "pages to draw from;", dict(collections.Counter(r["type"] for r in rows[:int(sys.argv[2])])), len({r["rel_path"] for r in rows[:int(sys.argv[2])]}), "documents")
    elif what == "run":
        claude, failed, t0 = Claude(), [], time.time()

        def work(r):
            try:
                one(claude, r["rel_path"], r["page"], r["folder"], Path(r["rel_path"]).stem)
            except PlanUsed:
                pass
            except Exception as e:
                failed.append(f"{r['folder'].parent.name} {r['page']}: {type(e).__name__}: {str(e)[:300]}")
        with ThreadPoolExecutor(RUN["settings"]["at_once"]) as ex:
            list(ex.map(work, pages_of(sys.argv[2])))
        print(f"{time.time() - t0:.0f} s; 5-hour allowance {claude.first or 0:.0%} -> {claude.used:.0%}, week {claude.week:.0%}. {claude.stop and 'Stopped: ' + claude.stop}")
        print("\n".join(failed))
        report(sys.argv[2])
    else:
        report(*sys.argv[2:])
