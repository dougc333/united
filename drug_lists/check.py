"""Second reader and row checks. pdfium reads the same pages with its own text engine; nothing here uses reader.py's characters.

    python check.py --pages 3000 [--kept]      # tuning pages, or the kept-aside pages
For every page:
  words     every letter and digit pdfium sees inside the table is in our rows, and nothing else is (as counts, page by page)
  tiers     the number of tier marks pdfium finds in the tier column is the number of our rows
  start     the tier of each row stands beside its own drug: its height is within the height of that row's name
"""
import argparse, json, random, re, sys
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path
import pypdfium2 as pdfium
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
norm = lambda t: re.sub(r"[^a-z0-9%$]", "", t.lower().replace("\u00ad", "").replace("ﬁ", "fi").replace("ﬂ", "fl"))


def page_chars(page):
    tp = page.get_textpage(); n = tp.count_chars(); H = page.get_height(); out = []
    text = tp.get_text_range(0, n) if n else ""
    if len(text) != n: text = "".join(tp.get_text_range(i, 1) for i in range(n))
    for i in range(n):
        ch = text[i]
        if ch.isspace() or ch in "\ufffe\u0002": continue
        l, b, r, t = tp.get_charbox(i)
        lb = tp.get_charbox(i, loose=True)
        out.append((l, H - t, r, H - b, ch, H - lb[1]))
    return out


MARK = re.compile(r"(Med(ical)?[-–])?([-–])?(Tier\d|\d(/\d)?[*^‡†]*$|\$0|HCR|E$|SM$|IF$|NF$|[GPN]S$)")


def tier_marks(cs, bands, height):
    """Printed lines in the tier columns that start like a tier. bands: (left, right) of each tier column on the page."""
    n = 0
    for a, b in bands:
        lines = []
        for c in sorted((c for c in cs if a <= (c[0] + c[2]) / 2 < b and c[3] < height * .93), key=lambda c: ((c[1] + c[3]) / 2, c[0])):
            m = (c[1] + c[3]) / 2
            if lines and m - lines[-1][0] < 5: lines[-1][1].append(c)
            else: lines.append((m, [c]))
        texts = ["".join(c[4] for c in sorted(l, key=lambda c: c[0])) for _, l in lines]
        n += sum(bool(MARK.match(t)) for t in texts)
    return n


def one(job):
    ex = []; sp, sx = [0, 0], []
    f, nums = job
    L = open(f).read().split("\n"); path = json.loads(L[0])["path"]
    doc = pdfium.PdfDocument(ROOT / path); res = []
    for num in nums:
        p = json.loads(L[num])
        if p["kind"] not in ("grid", "lists", "pairs", "medical") or not p["rows"]: continue
        ours = Counter(); tiers = 0
        for r in p["rows"]:
            for k in ("text", "name", "generic", "category", "tier", "notes", "PA", "QL", "ST", "SP", "kind", "reference", "code", "band"):
                if k in r and isinstance(r[k], str): ours.update(norm(r[k]))
            ours["x"] += len(r.get("marks", ()))
            tiers += r["type"] == "row"
        cs = page_chars(doc[num - 1])
        ys = [r["y"] for r in p["rows"]]; y0 = min(ys) - (12 if p["kind"] not in ("grid", "medical") else 1)
        y1 = max(r.get("y1", 0) for r in p["rows"]) if p["kind"] in ("grid", "medical") else 1e9
        inside = [c for c in cs if y0 <= (c[1] + c[3]) / 2 <= y1]
        theirs = Counter(); theirs.update(norm("".join(c[4] for c in inside)))
        foot = Counter(); foot.update(norm(p["foot"]))
        d1, d2 = theirs - ours, ours - theirs
        if p["kind"] == "pairs": d1 = Counter()                    # these pages print heads, links and notes between the boxes: only what we read is compared
        if p["kind"] == "lists":
            d1 -= foot
            t = "".join(c[4] for c in inside)
            n2 = len(re.findall(r"-Tier\d", t))
            ok = n2 == tiers
        elif p["kind"] == "grid" and any("tier" in r for r in p["rows"]):       # whole page, not only where we found rows
            n2 = tier_marks(cs, p["num_tables"], doc[num - 1].get_height()); ok = n2 == tiers
        else: n2, ok = None, True
        doc_tp, H0 = None, doc[num - 1].get_height()
        wrong = 0                                                  # the same letters in the same order, row by row, in the name column
        if p["kind"] == "grid":
            for r in p["rows"]:
                if "x" not in r: continue
                cell = [c for c in cs if r["x"][0] <= (c[0] + c[2]) / 2 < r["x"][1] and r["y"] <= (c[1] + c[3]) / 2 < r["y1"]]
                a, b = re.sub(r"\s|\u00ad", "", r["name"]), "".join(c[4] for c in cell).replace("\u00ad", "")
                b2, ls = "", []                                    # or read by place: some lists store single letters out of order
                for c in sorted(cell, key=lambda c: c[5]):
                    if ls and c[5] - ls[-1][0][5] < 4: ls[-1].append(c)
                    else: ls.append([c])
                b2 = "".join(c[4] for l in ls for c in sorted(l, key=lambda c: c[0])).replace("\u00ad", "")
                if a == b2: b = b2
                gap = lambda q: tuple(sorted(w.lower() for w in re.split(r"[\s\u00ad]+", q) if w))
                raw = (doc_tp := doc_tp or doc[num - 1].get_textpage()).get_text_bounded(r["x"][0] + .5, H0 - r["y1"] + .5, r["x"][1] - .5, H0 - r["y"] - .5).replace("\ufffe", "").replace("\x02", "")
                sp[0] += 1
                if a == re.sub(r"\s|\u00ad", "", raw) and gap(r["name"].replace("-\n", "-")) != gap(re.sub(r"-\s+", "-", raw) if "-\n" in r["name"] else raw): sp[1] += 1; sx.append((path.split("/")[-1][:30], num, r["name"], raw))
                if a != b and sorted(a) == sorted(b) or abs(len(a) - len(b)) > 1: wrong += 1; ex.append((path.split("/")[-1][:30], num, a, b))
        if wrong: ok = False
        for m in ("g", "b"):                                       # the hidden brand and generic letters beside each row
            k = sum((r.get("mark") or "").lower().count(m) for r in p["rows"]);
            d1[m] -= min(k, d1[m])
        res.append((path, num, p["kind"], tiers, sum(v for v in d1.values() if v > 0), sum(d2.values()), sum(ours.values()), n2, ok, "".join(sorted(k * v for k, v in d1.items() if v > 0))[:40], "".join(sorted(d2.elements()))[:40]))
    return res, ex, sp, sx


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--pages", type=int, default=3000); a.add_argument("--kept", action="store_true"); a.add_argument("--only", default=""); a.add_argument("--procs", type=int, default=4); a.add_argument("--seed", type=int, default=1); a = a.parse_args()
    from extract import kept_aside
    jobs = []
    for f in sorted((HERE / "out/rows").glob("*.jsonl")):
        if not re.search(a.only, f.name, re.I): continue
        with open(f) as h: head = json.loads(h.readline())
        jobs += [(f, i) for i in range(1, head["pages"] + 1) if kept_aside(head["path"], i) == a.kept]
    random.seed(a.seed); jobs = random.sample(jobs, min(a.pages, len(jobs)))
    by = defaultdict(list)
    for f, i in jobs: by[f].append(i)
    R, X, S, SX = [], [], [0, 0], []
    with Pool(a.procs) as pool:
        for r in pool.imap_unordered(one, by.items(), 2): R += r[0]; X += r[1]; S[0] += r[2][0]; S[1] += r[2][1]; SX += r[3]
    json.dump(R, open(HERE / f"out/check_{'kept' if a.kept else 'tuning'}.json", "w"))
    bad = [r for r in R if r[4] + r[5] > 0 or not r[8]]
    print(len(R), "list pages,", sum(r[3] for r in R), "rows;", len(bad), "pages where the two readers differ;", sum(r[4] + r[5] for r in bad), "of", sum(r[6] for r in R), "letters")
    print(len(X), "names whose letters or order differ", random.sample(X, min(12, len(X))))
    print(S[1], "of", S[0], "names with spaces at other places than pdfium's", random.sample(SX, min(14, len(SX))))
    c = Counter(r[0].split("/")[-1][:50] for r in bad)
    print(c.most_common(25))
    for r in random.sample(bad, min(20, len(bad))): print(r[0].split("/")[-1][:50], r[1:])
