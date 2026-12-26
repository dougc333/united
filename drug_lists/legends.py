"""What each code means, from the document's own words. Writes out/legends.json: document -> {code: meaning}; codes without a printed meaning are listed."""
import json, re
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path
import pymupdf
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
pymupdf.TOOLS.mupdf_display_errors(False)
COLUMN = {"PA": "Prior authorization", "QL": "Quantity limit", "ST": "Step therapy", "SP": "Specialty"}


def one(f):
    codes, columns, page, path = Counter(), False, None, None
    for l in open(f):
        r = json.loads(l); path = r["document"]
        codes.update(r["limits"]); page = page or r["page"]; columns |= "marks" in r["layout"]
        if r["tier marks"].strip(): codes.update(re.findall(r"[*^‡†§]+", r["tier marks"]))
        if r["tier"] and not r["tier"][0].isdigit(): codes[r["tier"]] += 1
    if not path: return None
    d = pymupdf.open(ROOT / path)
    # the foot of a list page first, then the pages before the list
    foot = d[page + 2 if page + 2 < len(d) else page - 1].get_text(sort=True)
    front = "\n".join(d[i].get_text(sort=True) for i in range(min(page, 14)))
    found = {}
    for c in codes:
        k = re.escape(c)
        for t in (foot, front):
            m = re.search(rf"(?:^|[;:\n\s]){k}\*? ?: ([A-Z$][^;\n]*(?:\n(?!\s*\d+\s*$)[^;\n]+)?)", t) or re.search(rf"(?:^|\s){k}\*?\s?\.{{3,}}\s*([^\n]+)", t) \
                or re.search(rf"(?:^|\n)\s*{k}\*?(?:\s*(?:=|[–—])|\s+-)\s*([^\n]+)", t) \
                or re.search(rf"(?:^|\n)[ \t]*{k}[ \t]*\n?[ \t]+([A-Z][^\n]+(?:\n[ \t]+[a-z(][^\n]+)*)", t) or (re.search(rf"(?:^|\n)\s*{k}\s?([A-Z][^\n]+)", t) if not c[0].isalnum() else None)
            if m:
                v = re.sub(r"\s+", " ", m.group(1))
                v = re.split(r"\s(?=(?:[A-Z][A-Z0-9/-]{0,5}|\d[A-Z])\*?(?:\s?\.{3,}| ?[:—=] ))", v)[0]        # the next code of the key
                v = re.split(r"\s\* May be", v)[0]; v = re.sub(r"(?<=[a-z]) ?\d{1,3}$", "", v.strip(" .;")).strip(" .;")
                if re.search(r"\b(TAB|CAP|INJ|SOL)\b|\d ?MG", v): continue                                   # a drug row, not the key
                found[c] = v; break
        else:
            if columns and c in COLUMN: found[c] = COLUMN[c] + " (column head)"
    return path, dict(codes), found


if __name__ == "__main__":
    with Pool(3) as pool: R = [r for r in pool.imap_unordered(one, sorted((HERE / "out/drugs").glob("*.jsonl")), 4) if r]
    json.dump({p: f for p, _, f in R}, open(HERE / "out/legends.json", "w"), indent=0, ensure_ascii=False)
    miss, mean = defaultdict(list), defaultdict(Counter)
    for p, c, f in R:
        for k, n in c.items():
            if k in f: mean[k][f[k][:90]] += 1
            else: miss[k].append((n, p.split("/")[-1][:40]))
    for k, v in sorted(mean.items()): print(k, v.most_common(3))
    print("NO MEANING FOUND")
    for k, v in sorted(miss.items(), key=lambda x: -sum(a for a, _ in x[1])): print(" ", k, sum(a for a, _ in v), "rows in", len(v), "documents", v[:2])
