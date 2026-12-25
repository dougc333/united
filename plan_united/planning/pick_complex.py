"""Which phase 1 documents are complex? Needs free_check.jsonl and run.db. Prints; writes nothing."""
import collections, json, sqlite3, sys
sys.path.insert(0, "../src")
import pick
from config import RUN_DB
rows = collections.defaultdict(dict)
for l in open("../planning/free_check.jsonl"):
    r, p, fail, other, words = json.loads(l)
    rows[r][p] = ([f.strip() for f in fail.split(",") if f.strip()] if isinstance(fail, str) else fail, other, words)
run = collections.defaultdict(dict)
for r, p, s, reader, usd in sqlite3.connect(RUN_DB).execute("select rel_path,page,status,reader,usd from pages"):
    run[r][p] = (s, reader, usd or 0)
out = []
for l in open("../planning/phase1_order.txt"):
    if l[0] == "#" or not l.strip(): continue
    r = l.strip(); ps = pick.pages_of(r); n = len(ps); done = run[r]
    left = [p for p in ps if p not in done or done[p][0] == "error"]
    costly = [p for p in ps if (rows[r].get(p, ([], 0, 0))[0] and (rows[r][p][1] > .03 or rows[r][p][2] < 5 or {"garbled letters", "letters of two scripts in one word", "no text"} & set(rows[r][p][0])))]
    fails = [p for p in ps if rows[r].get(p, ([],))[0]]
    person = [p for p in ps if done.get(p, ("",))[0] == "needs a person"]
    vis = [p for p in ps if (done.get(p, ("", ""))[1] or "").startswith("vision")]
    out.append((len(costly) / n, r, n, len(left), len(costly), len(fails), len(person), len(vis), sum(done.get(p, (0, 0, 0))[2] for p in ps)))
