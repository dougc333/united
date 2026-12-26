"""One record per provider, from the listings in providers/out. Free code: no model, nothing paid. The listings themselves are only read.

    bin/py provider_records/build.py                      builds provider_records/providers.db and report.json
    bin/py provider_records/build.py --runs v3-all extra-v3 --out provider_records/test.db

Which listings belong together:
    the same NPI (ten digits with a right check digit)                                   -> one provider
    no NPI, but the plan's own provider ID (12 or 14 digits, the last 3 are the office), which
        everywhere belongs to one NPI, and a name that shares a word with that provider  -> that provider, matched = 'provider id'
        belongs to no NPI, and all names under it share a word                           -> one provider without an NPI, matched = 'provider id'
    no NPI, but name, address and phone all the same as exactly one provider with an NPI -> that provider, matched = 'name, address, phone'
    no NPI, and name, address and phone all the same as each other                       -> one provider without an NPI, matched = 'name, address, phone'
    anything else                                                                        -> a provider of its own, has_npi = 0
A name alone never joins anything. People without an NPI who have the same full name as others in the same state are listed in possibly_same.
Only listings that pass every check are used. The others are counted in report.json, by reason."""
import argparse
import json
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "providers")]
import legend  # noqa: E402
from steps import luhn, norm  # noqa: E402

OUT = ROOT / "providers" / "out"
SCHEMA = """
create table documents(id integer primary key, run text, path text, file text, state text, title text, edition text, printed_date text, rules text, notes text);
create table legend(document int, foot int, code text, meaning text);
create table providers(id integer primary key, npi text, has_npi int, name text, kind text, names text, credentials text, groups text, provider_ids text, licenses text,
    specialties text, specialties_english text, languages text, languages_staff text, phones text, states text, counties text, new_patients text, patient_limits text, board_certified text,
    offices int, listings int, documents int, name_conflict int);
create table offices(id integer primary key, provider int, address text, city text, state text, zip text, county text, phones text, groups text, specialties text, hours text, web text,
    hospitals text, new_patients text, patient_limits text, listings int, documents int);
create table listings(id integer primary key, provider int, office int, document int, page int, run text, row int, matched text, name text, "group" text, specialty text, section text,
    phone text, codes text, notes text, meanings text, meanings_from_facing_page text, codes_without_meaning text, new_patients text, new_patients_from text, patient_limits text, fields text);
create table possibly_same(provider int, other int, state text, other_has_npi int);
create table conflicts(provider int, npi text, what text, listings text);
"""
DEGREE = re.compile(r",\s*([A-Z][A-Za-z/\-]{1,9})\s*(?=,|$)")
SEX = re.compile(r"\(?\b[MFXU]\b\)?")
ORG = re.compile(r"\b(?:inc|llc|pllc|corp|center|centre|clinic|hospital|pharmacy|services|health|medical|care|group|associates|laboratory|labs?|therapy|home|homes|system|dental|agency|company|ctr|"
                 r"transport\w*|supply|equipment|dept|county|school|district|foundation|institute|rehab\w*|surgery|imaging|radiology|walgreens|cvs|university|solutions|living|nursing|hospice)\b", re.I)


def person(name: str) -> bool:
    """The directories don't say who is a person. "Last, First, MD, (F)" is one; "St Marys Hospital" isn't."""
    if re.search(r"\([MFXU]\)|, [MFXU](?:,|$)", name):
        return True
    return bool(re.match(r"[^,]+, [A-Z][a-z'\-]+", name) and not ORG.search(name) or re.search(r",? (?:MD|DO|NP|PA|DDS|DMD|OD|RN|PHD|LCSW|LPC|LMFT|DC|DPM|BCBA|PT|OT|SLP|CRNA|CNM)\b", name) and not ORG.search(name))


def languages(fields: dict) -> tuple[list, list]:
    """(spoken by the provider, spoken by staff or an interpreter)"""
    own, staff = [], []
    for key, text in fields.items():
        if "language" not in key:
            continue
        who = own if key in ("languages", "provider_languages") else staff
        for part in re.split(r"\b(Provider|Staff|Interpreter)(?: Language\(s\))?\s*:", text):
            if part in ("Provider", "Staff", "Interpreter"):
                who = own if part == "Provider" else staff
                continue
            who += [x.title() if x.islower() or x.isupper() else x for x in (y.strip(" .") for y in re.split(r"[,;]", part)) if x]
    return own, staff


def english(specialty: str) -> str:
    """Some directories print a specialty in two or three languages: "Psychiatry / Psiquiatría". This is the first of them."""
    first = re.split(r"\s/\s|/\s|\s/", re.split(r"\s*Unless noted", specialty)[0])[0].strip()
    return first if len(first) > 3 else specialty


def kind_of(name: str) -> str:
    return "person" if person(name) else "organization" if ORG.search(name) or re.search(r"[\d&#]", name) or len(name.split()) not in (2, 3) else "unclear"


def tidy(name: str) -> str:
    """The name alone, without degrees, sex and codes: for comparing and for the search."""
    n = re.sub(r"\([MFXU]\)", " ", name)
    parts = [p.strip() for p in n.split(",") if p.strip()]
    keep = parts[:1] + [p for p in parts[1:] if not re.fullmatch(r"[A-Z][A-Z/\-]{1,9}|[A-Z]|PhD|PsyD", p) or len(p) == 1 and p not in "MFBXU"]
    return ", ".join(keep[:3]) if keep else name


def words(name: str) -> frozenset:
    return frozenset(re.findall(r"[a-z]{3,}", tidy(name).lower()))


def digits(phone: str) -> str:
    return re.sub(r"\D", "", phone)[-10:]


def ranked(values) -> list:
    return [v for v, _ in Counter(v for v in values if v).most_common()]


def document(db, run: str, path: str, pdf) -> dict:
    """State, title, edition and date, as printed on the first page."""
    first = pdf[0] if len(pdf) else None
    text = re.sub(r"\s+", " ", " ".join(pdf[i].get_text() for i in range(min(4, len(pdf)))))
    edition = re.search(r"\b(?:Spring|Summer|Fall|Autumn|Winter) 20\d\d\b", text)
    dates = re.findall(r"\b(\d{1,2})/(\d{1,2})/(20\d\d)\b", first.get_text() if first else "")               # a form number can carry an older date
    date = max(dates, key=lambda d: (int(d[2]), int(d[0]), int(d[1])), default=None)
    words_date = re.search(
        r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) (?:\d{1,2}, )?20\d\d\b", text)
    title = [s["text"].strip() for b in (first.get_text("dict")["blocks"] if first else []) for l in b.get("lines", []) for s in l["spans"] if s["text"].strip()]
    file = path.split("/")[-1]
    state = re.match(r"([A-Z]{2})[-_]", file)
    made = re.match(r"D:(\d{4})(\d\d)(\d\d)", pdf.metadata.get("creationDate") or "")
    return dict(run=run, path=path, file=file, state=state.group(1) if state else "", title=" ".join(title)[:300], edition=edition.group() if edition else "",
                printed_date="/".join(date) if date else words_date.group() if words_date else "", made="-".join(made.groups()) if made else "")


def hospital_names(dbs) -> set:
    """Names that stand alone as the whole hospital list of many providers, and aren't themselves two such names."""
    whole = defaultdict(set)
    for db in dbs.values():
        for f, npi, name in db.execute("select fields, npi, name from rows where fields like '%\"hospitals\"%' and problems=''"):
            h = json.loads(f).get("hospitals", "")
            if h and len(h) <= 70:
                whole[h].add(npi or name)
    known = set()
    for h in sorted((h for h, who in whole.items() if len(who) >= 3), key=len):
        if not split_hospitals(h, known):
            known.add(h)
    return known


def split_hospitals(text: str, known: set) -> list:
    """The one way to write the text as a row of known names; [] when there is none or more than one."""
    w = text.split(" ")
    ways = [[] for _ in range(len(w) + 1)]
    ways[0] = [[]]
    for i in range(1, len(w) + 1):
        for k in range(max(0, i - 12), i):
            if ways[k] and " ".join(w[k:i]) in known:
                ways[i] += [x + [" ".join(w[k:i])] for x in ways[k]][:3]
    return ways[-1][0] if len(ways[-1]) == 1 else []


def build(runs: list[str], target: Path) -> dict:
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    t0, count, left_out, nomean = time.time(), Counter(), Counter(), Counter()
    dbs = {r: sqlite3.connect(f"file:{OUT / r / 'providers.db'}?mode=ro", uri=True) for r in runs}
    tmp = target.with_suffix(".part")
    tmp.unlink(missing_ok=True)
    out = sqlite3.connect(tmp)
    out.executescript("pragma journal_mode=off; pragma synchronous=off;" + SCHEMA)
    docs, feet, foot_of = {}, {}, {}
    for run, db in dbs.items():
        for (path,) in db.execute("select distinct path from pages order by path").fetchall():
            pdf = pymupdf.open(str(ROOT / path))
            d = document(out, run, path, pdf)
            notes, i = Counter(), len(docs) + 1
            used = dict(db.execute("select foot, count(*) from pages where path=? group by foot", (path,)).fetchall())
            for f, text in db.execute("select foot, text from feet where path=?", (path,)):
                codes, general = legend.read_legend(text)
                feet[i, f] = codes
                for n in general:
                    notes[n] += used.get(f, 0)
                if used.get(f):
                    out.executemany("insert into legend values(?,?,?,?)", [(i, f, c, m) for c, m in codes.items()])
            common = [n for n, k in notes.most_common() if k >= 3][:12]          # a note under three pages or more is a note of the document
            out.execute("insert into documents values(?,?,?,?,?,?,?,?,?,?)", (i, run, path, d["file"], d["state"], d["title"], d["edition"], d["printed_date"] or d["made"] and f"file made {d['made']}",
                                                                           json.dumps(legend.rules(common)), json.dumps(common, ensure_ascii=False)))
            docs[run, path] = i
        for path, page, f in db.execute("select path, page, foot from pages"):
            foot_of[docs[run, path], page] = f
    print(f"{len(docs)} documents, {time.time() - t0:.0f}s", flush=True)
    known = hospital_names(dbs)
    print(f"{len(known)} hospital names, {time.time() - t0:.0f}s", flush=True)

    # --- the usable listings, in one sorted table
    work = target.with_suffix(".work")
    work.unlink(missing_ok=True)
    w = sqlite3.connect(work)
    w.executescript("pragma journal_mode=off; pragma synchronous=off; create table l(run text, row int, npi text, k text, same text, pid text, name text)")
    for run, db in dbs.items():
        batch = []
        for rid, problems, wrong, npi, name, address, zp, phone, own_id in db.execute("select id, problems, printed_wrong, npi, name, address, zip, phone, provider_id from rows"):
            count["listings read"] += 1
            if problems:
                left_out[problems] += 1
                continue
            good = npi if re.fullmatch(r"\d{10}", npi) and luhn(npi) and len(set(npi)) > 1 else ""
            same = "|".join((" ".join(sorted(words(name))), norm(address), digits(phone))) if words(name) and address and len(digits(phone)) == 10 else ""
            batch.append((run, rid, good, "", same, own_id[:-3] if re.fullmatch(r"\d{12}|\d{14}", own_id) and int(own_id) else "", name))
        w.executemany("insert into l values(?,?,?,?,?,?,?)", batch)
    w.execute("create index a on l(same, npi)")
    owner = {}
    for same, npis in groupby(w.execute("select distinct same, npi from l where same<>'' and npi<>'' order by same"), key=lambda r: r[0]):
        npis = [n for _, n in npis]
        owner[same] = npis[0] if len(npis) == 1 else ""
    # the plan's provider ID: which NPI and which names it stands with
    w.execute("create index c on l(pid)")
    of_id = {}
    for own_id, rs in groupby(w.execute("select distinct pid, npi, name from l where pid<>'' and pid in (select pid from l where npi='') order by pid"), key=lambda r: r[0]):
        rs = list(rs)
        npis, seen = {n for _, n, _ in rs if n}, [words(x) for _, _, x in rs if words(x)]
        one_name = bool(seen) and all(seen[0] & x for x in seen)
        of_id[own_id] = ("n" + next(iter(npis)) if len(npis) == 1 else "i" + own_id if not npis else "") if one_name else ""
    up, how = [], {}
    for rowid, same, own_id in w.execute("select rowid, same, pid from l where npi=''"):
        k = of_id.get(own_id, "") if own_id else ""
        way = "provider id" if k else ""
        if not k and same:
            k, way = ("n" + owner[same], "name, address, phone") if owner.get(same) else ("s" + same, "name, address, phone")
        up.append((k or f"x{rowid}", way, rowid))
        count["listings without an NPI"] += 1
        count["listings without an NPI, joined to one by " + way] += k[:1] == "n"
    w.execute("alter table l add column way text default ''")
    w.executemany("update l set k=?, way=? where rowid=?", up)
    count = +count
    w.execute("update l set k='n'||npi where npi<>''")
    w.execute("create index b on l(k)")
    print(f"sorted, {time.time() - t0:.0f}s", flush=True)

    cols = 'path, page, name, "group", provider_id, license, specialty, section, address, city, state, zip, phone, codes, notes, accepting, county, county_from, fields, npi'
    fetch = {r: db.cursor() for r, db in dbs.items()}
    pid = oid = lid = 0
    for key, group in groupby(w.execute("select k, run, row, npi, way from l order by k"), key=lambda r: r[0]):
        pid += 1
        L = []
        for _, run, row, own, way in group:
            r = dict(zip([c.strip(' "') for c in cols.split(",")], fetch[run].execute(f"select {cols} from rows where id=?", (row,)).fetchone()))
            r.update(run=run, row=row, doc=docs[run, r["path"]], fields=json.loads(r["fields"]), matched="npi" if own else way)
            here = lambda n: feet.get((r["doc"], foot_of.get((r["doc"], n))), {})  # noqa: E731
            mean = here(r["page"])
            codes = legend.split_codes(r["codes"], r["notes"])
            r["meanings"] = {c: mean[c] for c in codes if c in mean}
            # Kansas, Kentucky, Washington and others print the legend on every second page only: half of it left, half of it right
            near = {**here(r["page"] - 1), **here(r["page"] + 1)} if len(r["meanings"]) < len(set(codes)) else {}
            r["facing"] = {c: near[c] for c in codes if c not in mean and c in near}
            r["unknown"] = [c for c in codes if c not in mean and c not in near]
            count["codes"] += len(codes)
            count["codes with their meaning on the facing page"] += len(r["facing"])
            count["codes without a printed meaning"] += len(r["unknown"])
            for c in r["unknown"]:
                nomean[c] += 1
            note = [m for m in (r["meanings"] | r["facing"]).values() if re.search(r"closed to new|existing patients", m, re.I)]
            r["new"], r["limits"] = legend.new_patients(r["accepting"], note)
            r["new_from"] = "" if r["new"] == "not stated" else "footnote" if note else "entry"
            count["new patients: " + r["new"]] += 1
            count["listings with a patient limit"] += bool(r["limits"])
            r["hospitals"] = split_hospitals(r["fields"]["hospitals"], known) if r["fields"].get("hospitals") else []
            count["hospital lists"] += bool(r["fields"].get("hospitals"))
            count["hospital lists split into names"] += bool(r["hospitals"])
            r["board"] = bool(re.search(r"\([MFXU]\), B$", r["name"]) or any(re.match(r"board certified", m, re.I) for m in (r["meanings"] | r["facing"]).values()))
            L.append(r)
        # --- the name: the one printed in the most documents, then the most often, then the longest
        times, in_docs = Counter(r["name"] for r in L if r["name"]), defaultdict(set)
        for r in L:
            in_docs[r["name"]].add(r["doc"])
        names = sorted(times, key=lambda n: (-len(in_docs[n]), -times[n], -len(n), n))
        name = names[0] if names else ""
        base = words(name)
        clash = {n: times[n] for n in names[1:] if base and words(n) and not base & words(n)}
        npi = key[1:] if key[0] == "n" else ""
        offices = defaultdict(list)
        for r in L:
            offices[(norm(r["address"]), r["zip"][:5]) if r["address"] or r["zip"] else ("", digits(r["phone"]))].append(r)

        def summary(rows):
            say = Counter(r["new"] for r in rows if r["new"] != "not stated")
            return ("not stated" if not say else next(iter(say)) if len(say) == 1 else "differs by directory"), json.dumps(ranked(x for r in rows for x in r["limits"]), ensure_ascii=False)

        def js(values):
            return json.dumps(ranked(values), ensure_ascii=False)

        def county(rows):
            for source in ("heading", "entry"):
                c = ranked(r["county"] for r in rows if r["county_from"] == source)
                if c:
                    return c
            return ranked(r["county"] for r in rows)

        counties = []
        for rows in offices.values():
            oid += 1
            c = county(rows)
            counties += c[:1]
            f = lambda k: js(r["fields"].get(k, "") for r in rows)  # noqa: E731
            most = lambda k: (ranked(r[k] for r in rows) or [""])[0]  # noqa: E731
            hosp = js(h for r in rows for h in (r["hospitals"] or [r["fields"].get("hospitals", "")]))
            out.execute("insert into offices values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (oid, pid, most("address"), most("city"), most("state"), most("zip"), c[0] if c else "", js(r["phone"] for r in rows),
                        js(r["group"] for r in rows), js(r["specialty"] for r in rows), f("hours"), f("web"), hosp, *summary(rows), len(rows), len({r["doc"] for r in rows})))
            for r in rows:
                lid += 1
                out.execute("insert into listings values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (lid, pid, oid, r["doc"], r["page"], r["run"], r["row"], r["matched"], r["name"], r["group"], r["specialty"], r["section"],
                            r["phone"], r["codes"], r["notes"], json.dumps(r["meanings"], ensure_ascii=False) if r["meanings"] else "", json.dumps(r["facing"], ensure_ascii=False) if r["facing"] else "", ",".join(r["unknown"]), r["new"], r["new_from"],
                            "; ".join(r["limits"]), json.dumps(r["fields"], ensure_ascii=False) if r["fields"] else ""))
        kind = Counter(kind_of(n) for n in times.elements()).most_common(1)
        own, staff = [], []
        for r in L:
            a, b = languages(r["fields"])
            own, staff = own + a, staff + b
        out.execute("insert into providers values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            pid, npi, int(bool(npi)), name, kind[0][0] if kind else "", js(names), js(d for n in times.elements() for d in DEGREE.findall(re.sub(r"\([MFXU]\)", "", n)) if d.isupper() and len(d) > 1),
            js(r["group"] for r in L), js(r["provider_id"] for r in L), js(r["license"] for r in L), js(r["specialty"] for r in L), js(english(r["specialty"]) for r in L), js(own), js(staff), js(r["phone"] for r in L), js(r["state"] for r in L),
            js(counties), *summary(L), "yes" if any(r["board"] for r in L) else "not stated", len(offices), len(L), len({r["doc"] for r in L}), int(bool(clash))))
        count["providers"] += 1
        count["providers with an NPI"] += bool(npi)
        count["kind: " + (kind[0][0] if kind else "no name")] += 1
        count["providers with more than one office"] += len(offices) > 1
        count["offices"] += len(offices)
        if clash:
            count["providers with names that share no word"] += 1
            out.execute("insert into conflicts values(?,?,?,?)", (pid, npi, "name", json.dumps({name: times[name], **clash}, ensure_ascii=False)))
        if pid % 100000 == 0:
            print(f"{pid} providers, {lid} listings, {time.time() - t0:.0f}s", flush=True)
    # people with the same full name in the same state, at least one of them without an NPI: possibly the same person
    alike = defaultdict(list)
    for i, npi, name, states in out.execute("select id, npi, name, states from providers where kind='person'"):
        full = " ".join(sorted(re.findall(r"[a-z]+", tidy(name).lower())))
        if len(full.split()) > 1:
            for st in json.loads(states):
                alike[full, st].append((i, npi))
    pairs = [(a, b, st, int(bool(nb))) for (full, st), who in alike.items() if 1 < len(who) <= 30 for a, na in who if not na for b, nb in who if a != b]
    out.executemany("insert into possibly_same values(?,?,?,?)", pairs)
    count["people without an NPI who are possibly the same as another record"] = len({p[0] for p in pairs})
    count["people without an NPI who are possibly one certain provider with an NPI"] = sum(v == 1 for v in Counter(p[0] for p in pairs if p[3]).values())
    out.executescript("create index s1 on possibly_same(provider); create index p1 on providers(npi); create index p2 on providers(name); create index o1 on offices(provider); create index o2 on offices(state, county); create index o3 on offices(zip);"
                      "create index l1 on listings(provider); create index l2 on listings(office); create index l3 on listings(run, row); create index g1 on legend(document, foot);")
    out.execute("update documents set state=(select o.state from listings l join offices o on o.id=l.office where l.document=documents.id group by 1 order by count(*) desc limit 1) where state=''")
    out.commit()
    out.close()
    w.close()
    work.unlink()
    tmp.replace(target)
    count["listings used"] = lid
    report = {"runs": runs, "seconds": round(time.time() - t0), "counts": dict(sorted(count.items())), "left_out": dict(left_out.most_common()), "left_out_total": sum(left_out.values()),
              "codes_without_meaning": dict(nomean.most_common(30))}
    target.with_name("report.json" if target.name == "providers.db" else target.stem + "_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", default=["v3-all", "extra-v3"])
    ap.add_argument("--out", default=str(HERE / "providers.db"))
    a = ap.parse_args()
    print(json.dumps(build(a.runs, Path(a.out).resolve()), indent=1, ensure_ascii=False))
