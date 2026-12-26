"""out/rows/*.jsonl -> out/drugs/<document>.jsonl: one line per printed drug row, ready to search. Nothing printed is corrected or dropped.

    python clean.py [--procs 4] [--only REGEX]
"""
import argparse, json, re
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from extract import kept_aside
HERE = Path(__file__).resolve().parent
UNIT = r"(?:mg|mcg|gm|g|ml|l|meq|mmol|units?|unt|iu|%|mm|hr|act|cc|kg|mci|ppm|lf|billion|million|cfu|pfu|elu|unit)"
NUM = r"\d[\d,]*\.?\d*|\.\d+"
STRENGTH = re.compile(rf"(?<![\w.])(?:(?:{NUM})(?:\s?-\s?(?:{NUM}))*\s?/\s?)*(?:{NUM})(?:\s?-\s?(?:{NUM}))*\s?{UNIT}(?:\s?/\s?(?:{NUM})?\s?{UNIT})?(?![a-z])(?:\s?-\s?(?:{NUM})\s?{UNIT}(?:\s?/\s?(?:{NUM})?\s?{UNIT})?(?![a-z]))*", re.I)
FORM_WORDS = """tablet capsule solution suspension cream ointment gel lotion patch syringe pen injection powder granules packet spray foam shampoo
 inhaler aerosol suppository enema drops kit syrup elixir insert ring film lozenge gum liquid device strip swab pad implant concentrate emulsion oil wafer sponge cartridge vial""".split()
SHORT = dict(tab="tablet", cap="capsule", sol="solution", soln="solution", sus="suspension", susp="suspension", cre="cream", oin="ointment", oint="ointment", lot="lotion",
             inj="injection", pow="powder", gra="granules", aer="aerosol", sup="suppository", ene="enema", dro="drops", syp="syrup", elx="elixir", liq="liquid", chw="chewable tablet",
             loz="lozenge", pad="pad", mis="miscellaneous", dis="patch", spr="spray", gel="gel", kit="kit", emu="emulsion", con="concentrate", oil="oil", sha="shampoo", foa="foam", tbdp="tablet", tabs="tablet", caps="capsule", inh="inhaler", pak="packet", ins="insert", imp="implant")
ROUTES = "oral external topical ophthalmic otic nasal inhalation subcutaneous intramuscular intravenous injection rectal vaginal transdermal sublingual buccal mouth/throat".split()
CODE = re.compile(r"(?:\$0|[A-Z][A-Z0-9/]{0,5}(?:-[A-Z0-9]{1,2})?|\d[A-Z]|DX2RX)\*?(?=$| ?[<>≤≥]| ?\d+ years)")


def codes_of(req):
    """"PA; QL (8 tablets per day.); SP" -> PA, QL, SP. Words such as "generic for Climara" are no codes and stay in the printed text."""
    return [m.group(0).rstrip("*") for t in re.split(r"[;,:&]", re.sub(r"\([^)]*\)", ";", req)) for m in [CODE.match(t.strip())] if m]


def vocabulary(files):
    """Words printed inside a line anywhere: they decide whether "exter-" + "nal" is one word."""
    v = Counter()
    for f in files:
        for w in set(re.findall(r"[A-Za-z][A-Za-z'\-]+", re.sub(r"\\n", "\n", f.read_text()))): v[w.lower()] += 1
    return v


def join(t, vocab):
    """Printed lines of one cell -> one line."""
    out = ""
    for l in t.split("\n"):
        l = l.strip()
        if not out: out = l; continue
        a = re.search(r"([A-Za-z']+)([-\u00ad\u2010])$", out); b = re.match(r"([a-z']+|[A-Z']+)", l)
        if out.endswith("\u00ad"): out = out[:-1] + l                        # a soft hyphen is only a break
        elif out.endswith(("-", "\u2010")):
            whole, kept = (a.group(1) + b.group(1)).lower() if a and b else "", (a.group(1) + "-" + b.group(1)).lower() if a and b else ""
            out = out[:-1] + l if whole and vocab[whole] > vocab[kept] else out + ("" if a or out[-2:-1].isdigit() else " ") + l
        elif out.endswith("/"): out += l
        else: out += " " + l
    return re.sub(r"\s+", " ", out.replace("\u00ad", "")).strip()


def tier_of(t):
    """The printed tier -> (value, marks). Values: 1 to 6, 3/4, $0, HCR, E (excluded)."""
    s = re.sub(r"\s+", "", t)
    m = re.fullmatch(r"(?:Drug)?(?:Tier)?(\d(?:/\d)?)([*^‡†§+]*)", s, re.I)
    if m: return m.group(1), m.group(2)
    m = re.fullmatch(r"(?:Med(?:ical)?[-–])?(HCR(?:Prev(?:entive)?(?:Care)?)?|\$0|E|SM|IF|NC|NF|GS|PS|NS)([*^‡†§+]*)((?:Behav(?:ioral)?Health|HIV|STI)?)([*^‡†§+]*)", s, re.I)
    if m:
        v = "HCR" if m.group(1).upper().startswith("HCR") else m.group(1).upper()
        return v, m.group(2) + m.group(4) + (" " + re.sub(r"\s+", " ", t[t.find("$0") + 2:]).strip(" *^") if m.group(3) else "")
    return "", ""


def parts(name):
    """Name, strengths and form of a printed drug name. The printed name is always kept beside them."""
    s = [m.group(0) for m in STRENGTH.finditer(name)]
    words = re.findall(r"[A-Za-z/]+", re.sub(r"\((?:brand|generic) for.*?\)", "", name))
    form = next((w.lower() for w in words[1:] if w.lower().rstrip("s") in FORM_WORDS), "") or next((SHORT[w.lower()] for w in words[1:] if w.lower() in SHORT), "")
    route = next((w.lower() for w in words[1:] if w.lower() in ROUTES), "")
    cut = len(name)
    for i, m in enumerate(re.finditer(r"\S+", name)):
        w = m.group(0).lower().strip("(),")
        if i and (w in ROUTES or w.rstrip("s") in FORM_WORDS or w in SHORT or STRENGTH.match(name[m.start():]) or m.group(0).startswith("(")): cut = m.start(); break
    return name[:cut].strip(" -,"), s, form, route


def meta(path, head):
    n = Path(path).stem
    y = re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec)[a-z]*-?_?(20\d\d|\d\d)\b", n, re.I)
    return {"document": path, "list": n, "date in file name": f"{y.group(1).title()} {y.group(2) if len(y.group(2)) == 4 else '20' + y.group(2)}" if y else ""}


def one(job):
    f, vocab = job
    L = [json.loads(l) for l in open(f)]
    path, info = L[0]["path"], meta(L[0]["path"], "")
    out, main, sub, note, darkest, foots = [], "", "", "", 1, Counter()
    for p in L[1:]:
        if p["foot"]: foots[re.sub(r"\s*\d+$", "", p["foot"])] += 1
        if not out and not any(r["type"] == "row" for r in p["rows"]): continue      # headings of the pages before the list, "Medication tips"
        for i, r in enumerate(p["rows"]):
            if r["type"] == "category":
                t = re.sub(r"\s*\((?:cont\.?|continued)\)\s*$", "", r["text"], flags=re.I)
                if p["kind"] == "pairs": t = re.sub(r",?\s+Cont(inued|\.)?$", "", t)
                t = re.sub(r"(?<=\S) -(?=[A-Z][a-z])", " - ", t)       # some lists store no space after the dash, though one is printed
                note = ""
                if "part" in r and r["shade"] == .9:                  # Louisiana: class and parts stand beside the first drugs, but hold for the whole block
                    if not r["part"]:
                        below = []
                        for q in p["rows"][i + 1:]:
                            if q["type"] == "category" and not q["part"]: break
                            if q["type"] == "category": below.append(re.sub(r",?\s+Cont(inued|\.)?$", "", q["text"]))
                        main, sub = t, " > ".join(x for x in below if x.upper() != t.upper())
                    continue
                if r.get("part"):                                     # Louisiana, TennCare: a part of the class above
                    m = re.fullmatch(r"(.+?) (\(Covered for .*\))", t)   # a rule for the whole class, printed behind its name
                    sub, note = (m.group(1), m.group(2)) if m else (t, r.get("note", ""))
                    if sub.upper() == main.upper(): sub = ""
                    continue
                if r["shade"] >= 1:                                   # Medicaid lists: a white line below the grey class
                    if p["kind"] == "pairs": main, sub = t, ""
                    else: sub = t
                    continue
                darkest = min(darkest, r["shade"])                    # two shades: the darker is the class, the lighter its part
                if r["shade"] < darkest + .03: main, sub = t, ""
                else: sub = t
                continue
            name = join(r.get("name", ""), vocab)
            notes = join(r.get("notes", ""), vocab)
            if "side" in r and p["kind"] == "lists":
                m = re.match(r"Tier\s*(\d)\s*[;,]?\s*(.*)$", notes, re.S); tier, marks, req = (m.group(1), "", m.group(2)) if m else ("", "", notes)
            elif p["kind"] == "pairs": tier, marks, req = "", "", notes
            else: tier, marks = tier_of(r.get("tier", "")); req = notes
            codes = [k for k in ("PA", "QL", "ST", "SP") if r.get(k, "").strip().upper() == "X"]
            if p["kind"] == "medical":
                req = "; ".join(k for k, x in r["marks"].items() if x.strip().upper() == "X")
                codes = [c for w, c in (("Necessity", "PA"), ("Supply", "QL"), ("Step", "ST")) if w in req]
            if p["kind"] != "medical": codes += [c for c in codes_of(req) if c not in codes]
            base, strengths, form, route = parts(name)
            letters = [c for c in re.sub(r"\(.*?\)", "", base) if c.isalpha()]
            low = sum(c.islower() for c in letters) > len(letters) / 2 if letters else False
            generic = join(r.get("generic", ""), vocab)
            if "generic" not in r:
                m = re.fullmatch(r"([^a-z(]*[A-Z][^a-z(]*)\(([a-z][^()]*)\)", name) or ("IL-PDL" in info["list"] and re.fullmatch(r"([^a-z]*[A-Z]{3}[^a-z]*) ([a-z].*)", name))
                if m and not re.match(r"(brand|generic) for|cont", m.group(2)): generic = m.group(2).strip(); base, strengths, form, route = parts(m.group(1).strip()); low = False
            m = re.search(r"\((brand|generic) for ([^)]*)\)", name)
            kind = r.get("kind", "").lower()
            if not kind and "generic" not in r and p["kind"] != "pairs": kind = "generic" if low else "brand"        # these lists print brands in capitals and generics in small letters
            row = {**info, "page": p["page"], "y": r["y"], "category": re.sub(r"(?<=\S) -(?=[A-Z][a-z])", " - ", join(r.get("category", ""), vocab)) or main or sub, "subcategory": sub if main and not r.get("category") else "",
                   "drug": name, "name": base, "generic name": generic, "strength": strengths, "form": form, "route": route, "brand or generic": kind,
                   "stands for": f"{m.group(1)} for {m.group(2)}" if m else r.get("reference", "").replace("\n", " "),
                   "status": r.get("side", ""), "tier": tier, "tier as printed": re.sub(r"\s+", " ", r.get("tier", "")), "tier marks": marks, "limits": codes, "limits as printed": req}
            if note: row["rule for the whole class"] = note
            if p["kind"] == "medical": row["procedure code"], row["price band"], row["brand or generic"] = r["code"], r["band"], ""      # all names are in capitals there
            # checks of the row itself
            w = []
            if p["kind"] == "medical" and not (re.fullmatch(r"[A-Z]?\d{4,5}[A-Z]?", r["code"]) and re.fullmatch(r"(<=|>|\$\d+ -) \$\d+", r["band"]) and set(r["marks"].values()) <= {"X"}): w.append("medical row not as expected")
            if not name: w.append("no name")
            if p["kind"] in ("grid", "lists") and not tier and not r.get("kind") and ("tier" in r or p["kind"] == "lists"): w.append("tier not read: " + row["tier as printed"][:30])
            if any(r.get(k, "").strip().upper() not in ("", "X") for k in ("PA", "QL", "ST", "SP")): w.append("other text in a mark column")
            if p["kind"] == "lists" and len(re.findall(r"\bTier \d", notes)) != 1: w.append("not exactly one tier")
            if not re.search(r"[A-Za-z]{2}", name): w.append("name without letters")
            if req and not codes and not re.search(r"[a-z]{3}", req): w.append("unknown code: " + req[:30])
            if name.count("(") != name.count(")"): w.append("bracket open")
            if r.get("mark") and kind and {"g": "generic", "B": "brand"}.get(r["mark"]) != kind: w.append("mark and print differ: " + r["mark"])
            if w: row["check"] = w
            row["kept aside"] = kept_aside(path, p["page"]); row["layout"] = layout_of(p, r)
            if "medical drugs" in row["layout"]: row["category"] = row["subcategory"] = ""      # printed without classes, behind the pharmacy list
            out.append(row)
    dst = HERE / "out/drugs" / f.name
    dst.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out))
    return path, len(L) - 1, len(out), Counter(w.split(":")[0] for r in out for w in r.get("check", [])), Counter(p["kind"] for p in L[1:]), foots.most_common(1)


def layout_of(p, r):
    if p["kind"] == "medical": return "medical products, price band, marks"
    if p["kind"] in ("lists", "pairs"): return {"lists": "Medicaid, preferred and not", "pairs": "two columns, no tiers"}[p["kind"]]
    if "kind" in r: return "brand-generic table"
    if "category" in r: return "class, name, generic, tier, marks"
    if "PA" in r: return "name, generic, tier, marks"
    if "tier" not in r: return "name, generic (medical drugs, no tiers)"
    if "generic" in r: return "name, generic, tier, notes"
    return "name, tier, limits" + (" (two tables a page)" if any(x.get("table") for x in p["rows"]) else "")


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--procs", type=int, default=4); a.add_argument("--only", default=""); a = a.parse_args()
    (HERE / "out/drugs").mkdir(exist_ok=True)
    files = [f for f in sorted((HERE / "out/rows").glob("*.jsonl")) if re.search(a.only, f.name, re.I)]
    vocab = vocabulary(files)
    tot, bad, rep = 0, Counter(), []
    with Pool(a.procs) as pool:
        for r in pool.imap_unordered(one, [(f, vocab) for f in files], 4):
            tot += r[2]; bad += r[3]; rep.append(r)
    json.dump([(p, n, k, dict(b), dict(c), l) for p, n, k, b, c, l in rep], open(HERE / "out/clean_report.json", "w"), indent=0)
    print(len(files), "documents", tot, "rows", dict(bad.most_common()))
