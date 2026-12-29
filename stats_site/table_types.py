"""Counts the types of tables and picks an example page of each. Code only, no model.

    /Users/dc/united/bin/py stats_site/table_types.py
Provider directories: the layout that the reader found (../providers). Drug lists: the layout written with every row (../drug_lists).
Benefits and policies: the headings of each table that was read, against the spec files (../table_harness/specs/tables).
Writes data/table_types.json. Pictures are made by table_pictures.py."""
import json, os, re, sys
from collections import Counter, defaultdict
from pathlib import Path
from compute import open_db

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("UNITED_ROOT", HERE.parent))
OUT = HERE / "data/table_types.json"
PROVIDER = {"3 columns": "3 columns, most states", "5 columns": "5 columns, California", "4 columns": "4 columns, North Carolina", "table": "Table with lines", "New Jersey dentists": "New Jersey dentists"}
SPEC_NAMES = {"sbc_medical_events": "SBC: medical events", "sbc_questions": "SBC: important questions", "ma_medical_benefits": "Medicare Advantage: medical benefits", "ma_plan_costs": "Medicare Advantage: plan costs",
              "ma_prescription_costs": "Medicare Advantage: drug costs", "medicaid_comparison": "Medicaid beside the plan", "snp_health_needs": "Special needs plan: health needs", "handbook_services": "Handbook: covered services",
              "policy_cost_shares": "Policy: cost shares", "policy_dental": "Policy: dental", "policy_vision": "Policy: vision", "essential_plan_costs": "New York Essential Plan: costs", "pa_criteria": "Prior authorization criteria",
              "nj_dental_criteria_grid": "New Jersey dental criteria", "drug_alternatives": "Drug alternatives", "questions_and_answers": "Questions and answers"}


def slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def providers():
    pages, docs, rows = Counter(), defaultdict(set), defaultdict(list)
    for run in ("v3-all", "extra-v3"):
        f = ROOT / f"providers/out/{run}/providers.db"
        if not f.is_file(): continue
        with open_db(f) as c:
            for path, page, lay, n in c.execute("SELECT path, page, layout, rows FROM pages WHERE rows > 0"):
                if lay in PROVIDER: pages[lay] += 1; docs[lay].add(path); rows[lay].append((n, path, page))
    out = []
    for lay, n in pages.most_common():
        r = sorted(rows[lay]); _, path, page = r[len(r) // 2]
        out.append({"id": "provider-" + slug(lay), "name": PROVIDER[lay], "pages": n, "pdfs": len(docs[lay]), "path": path, "page": page, "spec": f"providers/specs/{lay.lower().replace(' ', '_')}.json"})
    return out


def drugs():
    pages, docs, rows = defaultdict(Counter), defaultdict(set), Counter()
    for f in sorted((ROOT / "drug_lists/out/drugs").glob("*.jsonl")):
        with f.open(encoding="utf-8") as h:
            for l in h:
                r = json.loads(l); lay = r["layout"]; pages[lay][r["document"], r["page"]] += 1; docs[lay].add(r["document"]); rows[lay] += 1
    out = []
    for lay, p in sorted(pages.items(), key=lambda x: -len(x[1])):
        mid = sorted((n, *k) for k, n in p.items())[len(p) // 2]
        out.append({"id": "drug-" + slug(lay), "name": lay[0].upper() + lay[1:], "pages": len(p), "pdfs": len(docs[lay]), "rows": rows[lay], "path": mid[1], "page": mid[2], "spec": None})
    return out


def benefits():
    sys.path.insert(0, str(ROOT / "table_harness/table_harness/pipelines"))
    import check_spec
    specs = check_spec.load(ROOT / "table_harness/specs/tables"); about = {s["table"]: s.get("description", "") for s in specs}
    pages, docs, seen, unknown, where, first = Counter(), defaultdict(set), defaultdict(list), Counter(), {}, defaultdict(set)
    total = tables = no_spec = 0
    f = ROOT / "dataflywheel/pages.jsonl"
    for x in map(json.loads, f.read_text(encoding="utf-8").splitlines()) if f.is_file() else []:
        if not x["tables"]: continue
        g = next((p for o in ("out_opus", "out_batch2", "out") if (p := ROOT / f"plan_united/{o}/{x['document']}/page-{x['page']:03d}/blocks.json").exists()), None)
        if not g: continue
        b = json.loads(g.read_text(encoding="utf-8")); b = b if isinstance(b, list) else b.get("blocks", []); kinds, here, other = set(), [], False; total += 1
        for t in b:
            if t.get("type") != "table" or not t.get("rows"): continue
            tables += 1; m = check_spec.sections(t["rows"], specs)
            for s, _, r in m: kinds.add(s["table"]); here.append((s["table"], len(r)))
            if not m:
                other = True; h = " | ".join(re.sub(r"\d[\d,.]*", "#", " ".join(str(c).split()))[:34] for c in t["rows"][0][:5] if c not in ("<<", "^^"))
                if h.strip(" |#$"): unknown[h] += 1; first[h].add(x["document"]); where.setdefault(h, (x["rel_path"], x["page"]))
        no_spec += other
        for k, n in here: seen[k].append((n, x["rel_path"], x["page"], len(kinds) == 1 and not other))
        for k in kinds: pages[k] += 1; docs[k].add(x["document"])
    out = []
    for k, n in pages.most_common():
        en = [s for s in seen[k] if "/es/" not in s[1] and not re.search(r"[-_](ES|SP)[-_.]", s[1])] or seen[k]
        en = [s for s in en if s[3]] or en; mid = sorted(en)[len(en) * 2 // 3]   # a page with this kind of table only, if there is one
        out.append({"id": "spec-" + slug(k), "name": SPEC_NAMES.get(k, k), "about": about.get(k, ""), "pages": n, "pdfs": len(docs[k]), "path": mid[1], "page": mid[2], "spec": f"table_harness/specs/tables/{k}.json"})
    return out, {"pages": total, "tables": tables, "pages_without_spec": no_spec, "headings": [{"heading": h, "tables": n, "pdfs": len(first[h]), "path": where[h][0], "page": where[h][1]} for h, n in unknown.most_common(25)]}


def count():
    b, rest = benefits(); return {"provider": providers(), "drug": drugs(), "benefit": b, "rest": rest}


if __name__ == "__main__":
    r = count(); OUT.parent.mkdir(exist_ok=True); tmp = OUT.with_suffix(".tmp"); tmp.write_text(json.dumps(r), encoding="utf-8"); tmp.replace(OUT)
    print({k: len(v) for k, v in r.items() if k != "rest"}, {k: v for k, v in r["rest"].items() if k != "headings"})
