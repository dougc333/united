"""Correlate the names we read with two public government lists. They point at rows to look at; they never change a row.

  FDA National Drug Code directory   public_lists/fda_ndc/product.txt     brand and generic names, forms, strengths
  RxNorm prescribable content (NLM)  public_lists/rxnorm/rrf/RXNCONSO.RRF names, brand names, ingredients, forms, strengths
Three questions per printed name:   word level: is each word of the name a word some public name has?
                                    name level: is the name itself in a public list?      strength level: does a public product of that name have the strength?
"""
import csv, glob, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
csv.field_size_limit(10**9)
n = lambda t: re.sub(r"[^a-z0-9]+", " ", t.lower().replace("'", "")).strip()


def public():
    names, words, strengths = set(), set(), defaultdict(set)
    def add(t, st=()):
        k = n(t)
        if not k: return
        names.add(k); words.update(k.split())
        w = k.split()
        for i in range(1, len(w) + 1):                                 # ENALAPRIL finds the strengths of enalapril maleate too
            strengths[" ".join(w[:i])].update(st)
    with open(HERE / "public_lists/fda_ndc/product.txt", encoding="latin-1") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            st = [x for x in re.findall(r"\d*\.?\d+", r["ACTIVE_NUMERATOR_STRENGTH"] or "")]
            for k in ("PROPRIETARYNAME", "NONPROPRIETARYNAME"):
                add(r[k] or "", st)
            add((r["PROPRIETARYNAME"] or "") + " " + (r["PROPRIETARYNAMESUFFIX"] or ""), st)
            for x in re.split(r"[;,]", (r["SUBSTANCENAME"] or "") + ";" + (r["NONPROPRIETARYNAME"] or "")): add(x, st)
    with open(HERE / "public_lists/rxnorm/rrf/RXNCONSO.RRF", encoding="utf-8") as f:
        for l in f:
            c = l.split("|")
            if c[11] == "RXNORM" or c[11] == "MTHSPL":
                add(c[14])
                for b in re.findall(r"\[([^\]]+)\]", c[14]): add(b, re.findall(r"\d*\.?\d+", c[14]))
                if c[12] in ("SCD", "SBD", "PSN", "SY"):
                    for m in re.finditer(r"([A-Za-z][A-Za-z \-,']+?) (\d*\.?\d+) ", c[14]): add(m.group(1), [m.group(2)])
    return names, words, strengths


if __name__ == "__main__":
    names, words, strengths = public()
    print(len(names), "public names,", len(words), "words")
    seen = defaultdict(lambda: [0, set(), None])                       # (layout, name) -> rows, strengths, an example
    for f in sorted(glob.glob(str(HERE / "out/drugs/*.jsonl"))):
        for l in open(f):
            r = json.loads(l)
            s = seen[(r["layout"], r["drug"], r["name"], r["generic name"])]; s[0] += 1; s[2] = s[2] or (r["list"], r["page"], r["kept aside"]); s[1].update(r["strength"])
    odd, out, tot = [], [], defaultdict(Counter)
    for (lay, drug, name, gen), (k, strs, ex) in seen.items():
        base = n(re.sub(r"\(.*?\)", " ", name)); w = [x for x in base.split() if not re.fullmatch(r"[\d.]+", x)]
        g = [x for x in n(gen).split() if len(x) > 3 and not re.search(r"\d", x)]
        t = tot[lay]; t["names"] += 1; t["rows"] += k
        whole = base in names; known = [x in words for x in w]
        t["name found"] += whole; t["rows: name found"] += k * whole
        allw = bool(w) and all(known); t["all words known"] += allw or whole; t["rows: all words known"] += k * (allw or whole)
        gunk = [x for x in g if x not in words]
        pub = {float(x) for x in strengths.get(base, ()) if x.strip(".")}                  # strengths of the public products of that name
        mine = [float(x.replace(",", "")) for st in strs for x in re.findall(r"\d[\d,]*\.?\d*|\.\d+", st.split("/")[0])]
        if pub and mine:
            good = all(any(abs(x * k - p) <= 1e-6 * max(1, p) for p in pub for k in (1, 10, .1, 1000, .001)) for x in mine)   # 0.1 % = 1 mg/g, 1000 mcg = 1 mg
            t["with strength and public product"] += 1; t["strength found"] += good; t["rows: with strength"] += k; t["rows: strength found"] += k * good
            if not good: odd.append({"layout": lay, "drug": drug, "strength": sorted(strs), "public": sorted(pub)[:14], "rows": k, "example": ex})
        if gen: t["generic names"] += 1; t["generic: long words known"] += not gunk
        if not (allw or whole) or gunk: out.append({"layout": lay, "drug": drug, "generic": gen, "unknown": [x for x, y in zip(w, known) if not y] + gunk, "rows": k, "example": ex})
    out.sort(key=lambda x: -x["rows"])
    json.dump(out, open(HERE / "out/public_unknown.json", "w"), indent=0)
    json.dump(sorted(odd, key=lambda x: -x["rows"]), open(HERE / "out/public_strength_odd.json", "w"), indent=0)
    json.dump({k: dict(v) for k, v in tot.items()}, open(HERE / "out/public_match.json", "w"), indent=1)
    for k, v in tot.items(): print(k, dict(v))
