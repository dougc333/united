"""All rows of the drug lists: python extract.py [--procs 3] [--only TEXT]. Writes out/rows/<document>.jsonl, one line per page."""
import argparse, hashlib, json, re, sys, time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
import pymupdf
import reader
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
ROWS = HERE / "out/rows"
TIERS = re.compile(r"(Tier ?)?([1-6](/\d)?(?! day)|\$0|HCR|E\b|SM|IF|NF|[GPN]S\b|Med)[\s*^‡†]*", re.I)
NAMES = re.compile(r"pdl|formular|drug-?list|findadrug|/pharmacy/|medication|contraceptive", re.I)


LOOKED = {"Tenncare-PDL.pdf": (1, 4, 5, 24, 26, 28, 31, 38, 53, 72), "PA-Community-Plan-for-Families-Medicaid-PDL.pdf": (16, 44), "TN-CoverKids-PDL.pdf": (135,), "PDL.pdf": (8, 9, 10, 11),
          **{f"{s}_Medical_PDL_20260828.pdf": (1, 4, 11) for s in ("CT", "HI", "NM", "CA")}, "CO-Small-Grp-Medical-PDL-Eff-Sept2026.pdf": (1, 4, 11)}


def documents():
    """English documents that are drug lists by their path, or hold strengths on two sampled pages."""
    out = []
    for l in open(HERE / "out/survey.jsonl"):
        r = json.loads(l)
        if "error" in r: continue
        if NAMES.search(r["path"]) and r["es"] <= r["en"] and not re.search(r"-ES\b|Spanish|_ES\b|-es\.pdf|reimbursement|Pharmacy-Directory|Updates?[-_ ]|PDL-Update|update-summary|Member-Summaries|Tracker", r["path"], re.I):
            out.append((r["path"], r["pages"]))
    return out


def slug(path):
    return re.sub(r"[^\w\-]+", "_", Path(path).stem)[:80] + "-" + hashlib.md5(path.encode()).hexdigest()[:6]


def kept_aside(path, page):
    """2 pages in 100, chosen by a hash: only for the final score. Nothing is tuned on them.
    Second draw: the first one (without "2#") was scored on Dec 26, 2026, and faults it showed were fixed afterwards. LOOKED: pages opened while fixing them."""
    draw = lambda t: int(hashlib.md5(t.encode()).hexdigest(), 16) % 50 == 0
    return draw(f"2#{path}#{page}") and not draw(f"{path}#{page}") and page not in LOOKED.get(Path(path).name, ())


def templates(doc):
    seen, step = Counter(), max(1, len(doc) // 60)
    for i in range(0, len(doc), step):
        p = doc[i]
        found = reader.learn(p, reader.chars(p), reader.geometry(p))
        if found: seen[tuple((b, r) for b, r, _ in found)] += 1
    return [list(t) for t, _ in seen.most_common()]


def near(a, b):
    return len(a) == len(b) and all(x[1] == y[1] and len(x[0]) == len(y[0]) and all(abs(p - q) < 4 for p, q in zip(x[0], y[0])) for x, y in zip(a, b))


def one(job):
    path, pages = job
    t = time.time()
    try: doc = pymupdf.open(ROOT / path)
    except Exception as e: return path, 0, 0, str(e)
    tpl = templates(doc)
    lines, n = [], 0
    for i in range(len(doc)):
        p = doc[i]
        try:
            cs, geo = reader.chars(p), reader.geometry(p)
            text = "".join(c[4] for c in cs)
            pg = reader.read_lists(p, i + 1, cs, geo)
            if pg.kind == "other":
                own = [(b, r) for b, r, _ in reader.learn(p, cs, geo)]
                t0 = next((t for t in tpl if own and near(own, t)), own or (tpl[0] if tpl else None))
                pg = reader.read_grid(p, i + 1, cs, geo, t0)
                if not own and pg.kind == "grid":                     # no table head: a real list page has a known tier in nearly every row
                    rs = [r for r in pg.rows if r["type"] == "row"]
                    ok = sum(bool(TIERS.match(r.get("tier", "").replace("\n", " "))) for r in rs)
                    if ok < .8 * len(rs): pg.kind, pg.rows, pg.problems = "other", [], []
                    else: pg.problems.append("no table head on this page")
                rs = [r for r in pg.rows if r["type"] == "row"]
                if pg.kind == "grid" and any("tier" in r for r in rs) and sum(bool(TIERS.match(r.get("tier", "").replace("\n", " "))) for r in rs) < .5 * len(rs):
                    pg = reader.Page(i + 1, "other", problems=["table without known tiers"])
                if pg.kind == "other" and not pg.problems: pg = reader.read_pairs(p, i + 1, cs, geo)
                if pg.kind == "other": pg = reader.read_medical(p, i + 1, cs, geo) if "COINSBAND" in re.sub(r"\s", "", text) else pg
        except Exception as e:
            pg = reader.Page(i + 1, "error", problems=[f"{type(e).__name__}: {e}"]); text = ""
        if pg.rows and re.search(r"Thisistheway\w*DrugProductsappear|HowdoIusemy(PDL|Prescription)", text.replace(" ", "").replace("\xa0", ""), re.I) and len(pg.rows) < 25:
            pg = reader.Page(i + 1, "other", problems=["example table on a how-to page"])
        dots = len(re.findall(r"(?:[.\ufffd] ?){5,}\s*\d+", text))
        if dots > 15: pg.kind, pg.rows = "index", []
        n += sum(r["type"] == "row" for r in pg.rows)
        lines.append(json.dumps({"page": i + 1, "kind": pg.kind, "kept_aside": kept_aside(path, i + 1), "rows": pg.rows, "foot": pg.foot,
                                 "problems": pg.problems, "num_tables": pg.cols, "chars": len(text.replace(" ", ""))}, ensure_ascii=False))
    (ROWS / (slug(path) + ".jsonl")).write_text("\n".join([json.dumps({"path": path, "pages": len(doc), "templates": tpl[:4]})] + lines) + "\n")
    return path, len(doc), n, round(time.time() - t, 1)


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--procs", type=int, default=3); a.add_argument("--only", default="", help="regular expression"); a = a.parse_args()
    ROWS.mkdir(parents=True, exist_ok=True)
    jobs = sorted((d for d in documents() if re.search(a.only, d[0], re.I)), key=lambda d: -d[1])
    print(len(jobs), "documents", sum(p for _, p in jobs), "pages", flush=True)
    with Pool(a.procs) as pool:
        for path, pages, n, s in pool.imap_unordered(one, jobs, 1):
            print(pages, n, s, path.split("/")[-1], flush=True)
