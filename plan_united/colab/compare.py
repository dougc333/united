"""On Colab: compare the open model's result on the test pages with the result Nous gave. Decides whether the full run may start."""
import collections, json, sqlite3, sys
from pathlib import Path
WORK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORK / "src"))
from lxml import html
import checks, table_notes
out = Path(sys.argv[1]); ref = json.loads((WORK / "reference.json").read_text())
db = sqlite3.connect(out / "run.db")
rows = {f"{d}/page-{p:03d}": (s, sec, f or "") for d, p, s, sec, f in db.execute("select document,page,status,seconds,fail from pages")}
def words(f):
    t = html.parse(str(f)).getroot(); a = t.find(".//article"); a = t if a is None else a
    return collections.Counter(checks.words(" ".join(a.itertext()))), [" ".join("".join(c.itertext()).split()) for c in a.iter("td", "th")]
res = []
for k, nous in ref.items():
    s = rows.get(k, ("missing", 0, ""))[0]
    if s in ("missing", "error"): res.append((0.0, 0.0, k, nous, s)); continue
    (a, ca), (b, cb) = words(WORK / "reference" / f"{k}.html"), words(out / k / "page.html")
    n = max(sum(a.values()), sum(b.values()), 1); ca, cb = collections.Counter(ca), collections.Counter(cb); m = max(sum(ca.values()), sum(cb.values()))
    res.append((sum((a & b).values()) / n if n > 1 else 1.0, sum((ca & cb).values()) / m if m else 1.0, k, nous, s))
good = ("clean", "fixed", "passed with notes", "blank", "tables need a look"); N = len(res)
mine, theirs = sum(r[4] in good for r in res) / N, sum(r[3] in good for r in res) / N
close = sum(r[0] >= .97 for r in res) / N
hard = [r for r in res if r[3] != "clean"]  # pages where the AI had to do something
hclose = sum(r[0] >= .97 for r in hard) / max(1, len(hard))
print(f"{N} test pages\n  passed the checks:            open model {mine:.1%}, Nous {theirs:.1%}\n  same words as Nous (97%+):    {close:.1%} of all pages, {hclose:.1%} of the {len(hard)} pages Nous had to work on")
t = [r[1] for r in res if r[1] < 1]; print(f"  pages with table cells that differ: {len(t)} (29 with the first version)")
fit = {"open model": 0, "Nous": 0}; lost = 0
for k in ref:
    f = out / k / "blocks.json"
    if not f.exists(): continue
    kept = json.loads((out / k / "check.json").read_text()); mine_, nous_ = json.loads(f.read_text()), json.loads((WORK / "reference" / f"{k}.json").read_text())
    a_, b_ = (table_notes.problems(out / k / "page.pdf", x, kept.get("text_layer_sound", True)) for x in (mine_, nous_))
    fit["open model"] += bool(a_["fail"]); fit["Nous"] += bool(b_["fail"]); lost += any(x["type"] == "table" for x in nous_) and not any(x["type"] == "table" for x in mine_)
print(f"  pages with a table that does not fit the PDF: open model {fit['open model']}, Nous {fit['Nous']}; pages where Nous has a table and the open model has none: {lost}")
print("  furthest from Nous:"); [print(f"    {r[0]:.0%} words, {r[1]:.0%} cells  {r[4]:18} {r[2]}") for r in sorted(res)[:12]]
ok = mine >= theirs - .03 and close >= .92 and hclose >= .88
(out / "verdict.json").write_text(json.dumps({"ok": ok, "passed": mine, "nous": theirs, "close": close, "close_hard": hclose, "worst": sorted(res)[:40]}))
print("\nRESULT:", "GOOD ENOUGH. The next step may start." if ok else "NOT GOOD ENOUGH. Please stop here and tell Claude; the results are saved in your Drive.")
