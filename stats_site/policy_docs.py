"""Finds the policy documents (what a plan covers and what the member pays) and checks that they belong together. Code only, no model.

    /Users/dc/united/bin/py stats_site/policy_docs.py        a few minutes. The Temporal workflow runs the same functions.
1. Recognise: by the words on the first six pages, never by the file name or folder.
2. Insurer: the company that the document names as issuer, and whether it belongs to UnitedHealth Group.
3. Same template: numbers, states and company names are taken out. Then: how much of its text does a document share with most others of its type?
Writes data/policy_docs.json"""
import json, os, re, sys, time, zlib
from collections import Counter, defaultdict
from multiprocessing import get_context
from pathlib import Path
from compute import db

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("UNITED_ROOT", HERE.parent))
OUT = HERE / "data/policy_docs.json"
I = re.I
# id, name, what it is, like in GEHA, pattern(s) that must all be on the first six pages, least pages
TYPES = [
    ("individual_policy", "Individual medical policy", "The full contract of a plan that a person buys on the exchange.", "medical brochure", [r"Individual (Exchange )?(Medical |Health )?(Insurance )?(Policy|Evidence of Coverage)|individual direct payment Contract|Individual Health Coverage Program", r"Total Premium|Premium Mode|Agreement and Consideration|standard policy form|direct payment Contract"], 40),
    ("group_certificate", "Small-group medical certificate", "The full contract of a plan that an employer buys.", "medical brochure", [r"Certificate of Coverage|Group Medical Policy", r"legal document between|This Policy is entered into by"], 40),
    ("subscriber_contract", "New York Essential Plan contract", "The full contract of the state's low-cost plan.", "medical brochure", [r"Essential Plan|Plan Essential", r"Subscriber Contract|Contrato de suscriptor"], 40),
    ("sbc", "Summary of Benefits and Coverage", "The federal short form: costs for common medical events.", "benefits at a glance", [r"Summary of Benefits and Coverage:? ?What this Plan Covers"], 4),
    ("dental_plan", "Dental plan summary", "Deductible, yearly limit and share paid for each dental service.", "dental brochure", [r"dental plan", r"Annual Deductible"], 1),
    ("medicare_guide", "Medicare Advantage plan guide", "Summary of benefits with the enrollment form.", "benefits at a glance", [r"Summary of Benefits|Resumen de Beneficios", r"[HRS]\d{4}[- ]\d{3}", r"Medicare"], 20),
    ("medicaid_handbook", "Medicaid member handbook", "What Medicaid members are covered for, and how to use it.", "medical brochure", [r"Member Handbook|Manual (del|para) (Miembro|Afiliad|miembros)", r"Medicaid|Community Plan"], 50),
    ("travel_policy", "Travel medical policy", "Short-term cover for trips, sold as SafeTrip.", "", [r"UnitedHealthcare Global", r"travel|trip"], 8),
]
# Companies of UnitedHealth Group that print another name than UnitedHealthcare or Optum. Only add one after checking it.
GROUP = r"United ?Health ?care|UnitedHealth Group|Optum|MAMSI|Optimum Choice|Oxford Health|Golden Rule|All Savers|Unimerica|Unison Health|Care Improvement Plus|U\.? ?S\.? Behavioral Health Plan|Rocky Mountain H|Neighborhood Health Partnership|Sierra Health|Health Plan of Nevada|Peoples Health|Preferred Care|National Pacific Dental|Dental Benefit Providers|Nevada Pacific Dental|Solstice"
BRAND = re.compile(GROUP + r"|\b(why|my)?uhc\w*\.com|UHCCommunityPlan", I)
# The company that carries the risk: a group company or another insurer, with the legal ending of its name.
INSURER = re.compile(r"((?:United ?Healthcare|UnitedHealthcare|MAMSI|Optimum Choice|Oxford|Rocky Mountain|Golden Rule|All Savers|Unimerica|Centurion|Neighborhood|Sierra|Health Plan of Nevada|Jefferson|BCS)[A-Za-z ,.&\-]{0,60}?(?:Insurance Company(?: of (?:New York|the River Valley|Illinois|America))?|Casualty Company|Health Maintenance Organization|Inc\.|HMO))")
STATES = "Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming"
SPANISH = re.compile(r"\b(usted|para|los|las|del|una|con|su)\b", I)


def flat(s): return re.sub(r"\s+", " ", s)


def kind(first):
    text = flat(" ".join(p[:6000] for p in first))
    for id_, _, _, _, pats, _ in TYPES:
        if all(re.search(p, text, I) for p in pats): return id_


def words(text):
    """The text as a set of eight-word pieces, without what may differ: numbers, states, company names."""
    t = re.sub(GROUP, " ", flat(text), flags=I); t = re.sub(rf"\b({STATES})\b", " ", t)
    w = re.findall(r"[^\W\d_]{2,}", t.lower())
    return {h for h in (zlib.crc32(" ".join(w[i:i + 8]).encode()) for i in range(len(w) - 7)) if h % 4 == 0}   # every fourth piece is enough to compare


def issuer(head, text):
    """The insurer named most often on the first six pages, else in the whole document. "Services, Inc." companies only administer."""
    for t in (head, text):
        names = Counter(re.sub(r"\s+", " ", re.sub(r".*(?:trade name of|comercial de|product of|offered by|ofrecido por) ", "", m)).strip(" ,") for m in INSURER.findall(t) if not re.search("Services", m))
        if names: return names.most_common(3)
    return []


def read(job):
    path, n = job
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        with pymupdf.open(ROOT / path) as d:
            first = [d[i].get_text() for i in range(min(6, len(d)))]; k = kind(first)
            if not k or n < next(t[5] for t in TYPES if t[0] == k): return [path, n, None]
            text = "\n".join(p.get_text() for p in d)
    except Exception as e: return [path, n, "not on disk" if not (ROOT / path).exists() else "error"]
    head = flat(" ".join(first)); body = flat(text); w = re.findall(r"\w+", body[:40000])
    form = re.search(r"\b((?:SBN|POL|COC|EOC|CSNY|IEXPOL|EX[A-Z]{2})(\d{2})[\w.\-]{3,40})", head); year = re.findall(r"\b(20[12]\d)\b", head)
    return [path, n, k, {"lang": "Spanish" if w and len(SPANISH.findall(body[:40000])) > .06 * len(w) else "English", "form": form.group(1) if form else "", "year": "20" + form.group(2) if form else Counter(year).most_common(1)[0][0] if year else "",
                         "issuers": issuer(head, "" if k == "medicaid_handbook" else body)   # the handbooks end with a privacy notice that names every company of the group
                         , "group_named": bool(BRAND.search(head)), "pieces": words(text)}]


def scan(beat=lambda n, of: None, workers=None):
    with db() as c:
        # provider directories are left out by route; one copy of files that are the same
        jobs = c.execute("SELECT rel_path, page_count FROM documents WHERE is_canonical_doc=1 AND error IS NULL AND doc_id NOT IN (SELECT doc_id FROM canonical_pages WHERE route_category='provider_directory') ORDER BY page_count DESC").fetchall()
    fam, seen, t = defaultdict(list), Counter(), 0
    with get_context("fork" if sys.platform == "linux" else "spawn").Pool(workers or max(1, (os.cpu_count() or 4) - 2)) as pool:
        for i, r in enumerate(pool.imap_unordered(read, jobs, chunksize=4), 1):
            if len(r) == 4: fam[r[2]].append(r)
            else: seen[r[2] or "other"] += 1
            if i % 40 == 0: beat(i, len(jobs))
    return {"read": len(jobs), "not_on_disk": seen["not on disk"], "errors": seen["error"], "types": [check(t, fam.get(t[0], [])) for t in TYPES]}


def check(t, rows):
    out = {"id": t[0], "name": t[1], "about": t[2], "like": t[3], "documents": len(rows), "pages": sum(r[1] for r in rows), "groups": []}
    names, outside = Counter(), []
    for r in rows:
        who = r[3]["issuers"]; names[who[0][0] if who else "none named"] += 1
        if not r[3]["group_named"]: outside.append(r[0])
    out["issuers"] = names.most_common(12); out["parent_named"] = len(rows) - len(outside); out["parent_missing"] = outside[:10]
    # Same language and year first, because a translation or a new edition shares no or fewer words.
    by = defaultdict(list)
    for r in rows: by[r[3]["lang"]].append(r)
    for lang, docs in sorted(by.items(), key=lambda x: -len(x[1])):
        times = Counter(p for r in docs for p in r[3]["pieces"]); core = {p for p, k in times.items() if k >= max(2, len(docs) / 2)} if len(docs) > 2 else {p for p, k in times.items() if k == len(docs)}
        each = []
        for r in docs:
            own = r[3]["pieces"]; each.append({"path": r[0], "pages": r[1], "year": r[3]["year"], "form": r[3]["form"], "issuer": r[3]["issuers"][0][0] if r[3]["issuers"] else "", "shared": round(100 * len(own & core) / (len(own) or 1)), "core": round(100 * len(own & core) / (len(core) or 1))})
        each.sort(key=lambda e: e["shared"]); mid = each[len(each) // 2]["shared"]
        # Variants: documents that share at least 80% of the smaller one's pieces with the first document of the variant.
        heads = []
        for r in sorted(docs, key=lambda r: -len(r[3]["pieces"])):
            own = r[3]["pieces"]
            for h in heads:
                if own and len(own & h["set"]) >= .8 * len(own): h["n"] += 1; break
            else: heads.append({"set": own, "n": 1, "path": r[0]})
        heads.sort(key=lambda h: -h["n"])
        out["groups"].append({"lang": lang, "documents": len(docs), "shared_median": mid, "shared_low": each[0]["shared"], "shared_high": each[-1]["shared"], "variants": [{"documents": h["n"], "example": h["path"]} for h in heads][:8], "variant_count": len(heads), "years": Counter(e["year"] for e in each).most_common(4), "docs": each})
    return out


def save(result):
    OUT.parent.mkdir(exist_ok=True); tmp = OUT.with_suffix(".tmp"); tmp.write_text(json.dumps(result), encoding="utf-8"); tmp.replace(OUT)
    return {k: v for k, v in result.items() if k != "types"} | {"types": {t["name"]: t["documents"] for t in result["types"]}}


if __name__ == "__main__":
    t = time.time(); print(save(scan(lambda n, of: print(f"{n} of {of}", flush=True) if n % 200 == 0 else None, int(sys.argv[1]) if len(sys.argv) > 1 else None)), f"{time.time() - t:.0f} s")
