"""The printed index at the back names every drug with its page. Each entry must be found among our rows of that page.

An independent count of missed drugs: other pages of the PDF, made by the list's own publisher.  python index_check.py [--only REGEX]
"""
import argparse, json, re
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path
import pymupdf
import reader
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
norm = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())
ENTRY = re.compile(r"^(.*?)(?:[.\ufffd]\s*){2,}(\d+(?:\s*,\s*\d+)*)\s*$")
ENTRY2 = re.compile(r"^(.*?[^\d\s,.])\s*,?\s+(\d{1,3}(?:\s*,\s*\d{1,3})*)$")


def entries(page):
    """Index lines in reading order, column by column -> (name, printed pages)"""
    out, held = [], ""
    ls = []
    for b in page.get_text("dict", flags=reader.FLAGS)["blocks"]:
        for l in b.get("lines", []):
            t = "".join(s["text"] for s in l["spans"])
            if t.strip(): ls.append((l["bbox"][0], l["spans"][0]["origin"][1], l["bbox"][2], t))
    # pieces of one printed line, then columns by where the lines start
    ls.sort(key=lambda l: (round(l[1]), l[0])); rows = []
    for x0, y, x1, t in ls:
        if rows and abs(rows[-1][1] - y) < 1.5 and -2 < x0 - rows[-1][2] < 14 and not re.search(r"[.\ufffd]\s*\d+\s*$", rows[-1][3]) and not re.search(r"[a-z)A-Z] ?\d{1,3}$", rows[-1][3]): rows[-1][2] = x1; rows[-1][3] += (" " if x0 - rows[-1][2] > 1 else "") + t
        else: rows.append([x0, y, x1, t])
    dotted = sum(bool(ENTRY.match(r[3])) for r in rows) > .2 * len(rows)
    starts = [min(g) for g in reader.cluster([r[0] for r in rows], 25)]
    rows.sort(key=lambda r: (max(i for i, s in enumerate(starts) if r[0] >= s - 1), r[1]))
    for x0, y, x1, t in rows:
        t = re.sub(r"\s+", " ", t).strip()
        if re.fullmatch(r"[A-Z]|\d+|Index.*|.*Index", t): held = ""; continue
        m = ENTRY.match(t) or (None if dotted else ENTRY2.match(t))
        if m: out.append(((held + " " + m.group(1)).strip(" ."), [int(x) for x in re.findall(r"\d+", m.group(2))])); held = ""
        else: held = (held + " " + t).strip() if len(held) < 160 else ""
    return out


def one(f):
    L = [json.loads(l) for l in open(f)]
    path = L[0]["path"]; last = max((p["page"] for p in L[1:] if p["rows"]), default=0); idx = [p["page"] for p in L[1:] if p["kind"] == "index" and p["page"] > last - 3]
    if len(idx) < 2: return None
    drugs = defaultdict(list)
    for l in open(HERE / "out/drugs" / f.name):
        r = json.loads(l); drugs[r["page"]].append(norm(r["drug"]) + "|" + norm(r["generic name"]))
    doc = pymupdf.open(ROOT / path); E = [e + (i,) for i in idx if i > 15 for e in entries(doc[i - 1]) if len(norm(e[0])) > 1]
    if not E: return None
    has = lambda n, p: any(d.startswith(n) or n in d for d in drugs.get(p, ()))
    shift = max(range(-3, 31), key=lambda s: sum(has(norm(n), ps[0] + s) for n, ps, _ in E[::7]))
    ok = near = unclear = 0; miss = []
    for n, ps, i in E:
        # entries the parser ran together ("alclometasone 349 ALCOHOL PREP PADS"): cut where a number is the page of the words before it
        cut = True
        while cut:
            cut = False
            for m in re.finditer(r"(?<=[A-Za-z)%.\s\d])(\d{1,3}(?:, ?\d{1,3})*)\s(?=[A-Za-z(])", n):
                left, q = norm(n[:m.start()]), int(re.match(r"\d+", m.group(1)).group(0)) + shift
                if len(left) > 3 and any(has(left, q + k) for k in (0, 1, -1)): unclear += 1; n = n[m.end():]; cut = True; break
        for q in ps:
            q += shift
            if has(norm(n), q): ok += 1
            elif has(norm(n), q + 1) or has(norm(n), q - 1): near += 1
            else: miss.append((n, q, i, min((abs(k - q) for k in list(drugs) if has(norm(n), k)), default=0)))
    return path, shift, ok, miss, near, unclear


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--only", default=""); a.add_argument("--procs", type=int, default=3); a = a.parse_args()
    R = []
    with Pool(a.procs) as pool:
        for r in pool.imap_unordered(one, [f for f in sorted((HERE / "out/rows").glob("*.jsonl")) if re.search(a.only, f.name, re.I)], 2):
            if r: R.append(r)
    json.dump(R, open(HERE / "out/index_check.json", "w"), indent=0)
    ok, near, un, m = sum(r[2] for r in R), sum(r[4] for r in R), sum(r[5] for r in R), sum(len(r[3]) for r in R)
    print(len(R), "documents with an index;", ok, "entries found on their page;", near, "on the page beside it;", un, "found after taking run-together entries apart;", m, "not found,", sum(x[3] > 0 for r in R for x in r[3]), "of those elsewhere in the list")
    for r in sorted(R, key=lambda r: -len(r[3]))[:25]: print(r[2], len(r[3]), "shift", r[1], r[0].split("/")[-1][:50], [x for x in r[3][:6]])
