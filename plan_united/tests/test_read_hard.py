"""The reading loop with a stand-in for the LLM: no call leaves this Mac. Run: python tests/test_read_hard.py"""
import copy, json, sqlite3, sys, tempfile
from pathlib import Path
HOME = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(HOME / "src"))
import join_tables, read_hard as R
db = sqlite3.connect(HOME / "out_batch2/run.db")
rows = db.execute("select rel_path,page,document from pages where status='passed by code' and tables=1 and words between 150 and 500 order by rel_path,page limit 400").fetchall()[::80]
big = db.execute("select rel_path,page,document from pages where status='passed by code' and tables=1 and words>1500 order by words limit 3").fetchall()
raw = lambda d, p: [{k: v for k, v in b.items() if k in ("type", "text", "rows", "level", "marker")} for b in json.loads((HOME / f"out_batch2/{d}/page-{p:03d}/blocks.json").read_text()) if b["type"] not in ("figure", "watermark")]
ok = {"answers": {k: "ok" for k in R.QUESTIONS}, "issues": []}
def wrong(printed, shown): return {"answers": {**ok["answers"], "table_cells": "wrong"}, "issues": [{"question": "table_cells", "block": "b1", "printed": printed, "shown": shown, "why": "wrong row", "serious": True}]}
def play(work, answer, limit=12):
    n = 0
    while n < limit:
        asked = list(work.requests())
        if not asked: break
        work.take({r["custom_id"]: {"text": json.dumps(answer(r["custom_id"])), "in": 1, "out": 1} for r in asked}); n += 1
    return n
def new(rs):
    w = R.Work(tempfile.mkdtemp()); w.start([f"{r}\t{p}" for r, p, _ in rs]); return w
# 1 a right page passes in one round
w = new(rows); play(w, lambda k: {"language": "en", "blocks": raw(*rows[int(k[1:6])][2:0:-1])} if "read" in k else ok)
assert all(s["state"] == "done" and len(s["tries"]) == 1 for s in w.all() if not R.errors(s["tries"][0])[1]), w.status(); print("ok  right pages pass at once", w.status()["rounds"])
# 2 an error that gets corrected: two rounds
w = new(rows[:1]); play(w, lambda k: {"language": "en", "blocks": raw(*rows[0][2:0:-1])} if "read" in k else wrong("a", "b") if k.endswith("judge-1") else ok)
assert w.all()[0]["state"] == "done" and len(w.all()[0]["tries"]) == 2; print("ok  a corrected page passes in round 2")
# 3 an error that never goes away stops at the limit and is flagged
w = new(rows[:1]); n = play(w, lambda k: {"language": "en", "blocks": raw(*rows[0][2:0:-1])} if "read" in k else wrong("a", "b"))
assert w.all()[0]["state"] == "needs a person" and len(w.all()[0]["tries"]) == R.ROUNDS and n == 2 * R.ROUNDS; print("ok  stops after", R.ROUNDS, "rounds and is flagged, not passed")
# 4 answers that are no JSON: asked again twice, then flagged
w = new(rows[:1]); n = play(w, lambda k: "nonsense"); assert w.all()[0]["state"] == "needs a person" and n == 3; print("ok  unusable answers end after 3")
# 5 a false claim of the judge is dropped
r = raw(*rows[0][2:0:-1]); w = new(rows[:1]); play(w, lambda k: {"language": "en", "blocks": r} if "read" in k else {**ok, "issues": [{"question": "words", "block": "b1", "printed": "x", "shown": "words that are not in it", "why": "", "serious": True}]})
assert w.all()[0]["state"] == "done"; print("ok  a false claim doesn't send the page back")
# 6 a wrong number is seen by code even when the judge is content
import re
bad = json.loads(re.sub(r"\d{3,}", lambda m: str(int(m[0]) + 7), json.dumps(r), count=1)); w = new(rows[:1])
play(w, lambda k: {"language": "en", "blocks": bad if k.endswith("read-1") else r} if "read" in k else ok); s = w.all()[0]
print("ok " if len(s["tries"]) == 2 and s["state"] == "done" else "FAIL", "a wrong number goes back although the judge said ok", bad != r)
assert bad == r or len(s["tries"]) == 2
# 7 a very dense page in bands: nothing lost
for rel, p, d in big:
    whole = [b for b in raw(d, p)]; t = max((b for b in whole if b["type"] == "table"), key=lambda b: len(b["rows"])); head, body = t["rows"][0], t["rows"][1:]
    w = new([(rel, p, d)]); asked = list(w.requests()); m = len(asked); size = -(-len(body) // m)
    w.take({r["custom_id"]: {"text": json.dumps({"language": "en", "blocks": [{"type": "table", "rows": [head, *body[k * size:(k + 1) * size]]}]})} for k, r in enumerate(asked)})
    got = [b for b in w.all()[0]["tries"][0]["blocks"] if b["type"] == "table"]
    assert m > 1 and len(got) == 1 and len(got[0]["rows"]) == len(t["rows"]), (m, len(got), len(got[0]["rows"]), len(t["rows"])); print("ok ", m, "bands joined to one table of", len(t["rows"]), "rows")
# 8 the join check notices a lost and a doubled row
pages = {1: [{"type": "table", "id": "b1", "box": None, "text": "", "rows": [["Service", "You pay"], ["Doctor visit", "$20"], ["Lab", "$5"]]}], 2: [{"type": "table", "id": "b1", "box": None, "text": "", "rows": [["Service", "You pay"], ["X-ray", "$40"]]}]}
f = join_tables.join(pages); assert len(f) == 1 and len(f[0]["rows"]) == 4 and not join_tables.check(pages, f)
lost = copy.deepcopy(f); lost[0]["rows"].pop(); lost[0]["source"].pop(); twice = copy.deepcopy(f); twice[0]["rows"].append(twice[0]["rows"][-1]); twice[0]["source"].append(twice[0]["source"][-1])
assert join_tables.check(pages, lost) and join_tables.check(pages, twice); print("ok  lost and doubled rows are noticed")
# 9 words called missing: a true claim stands although the same words are elsewhere in our text
two = [{"type": "table", "text": "", "rows": [["Doctor visit", "$15 per visit"], ["Lab", ""]]}]; claim = {"question": "complete", "printed": "$15 per visit", "shown": ""}
pdf = "Doctor visit $15 per visit Lab $15 per visit"; full = [{**two[0], "rows": [two[0]["rows"][0], ["Lab", "$15 per visit"]]}]
assert R.look_up(claim, two, pdf) == "stands" and R.look_up(claim, full, pdf) == "false" and R.look_up(claim, full, "") == "stands"
print("ok  a missing cell is not excused by the same words in another row")
