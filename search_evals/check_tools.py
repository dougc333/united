"""Distances and languages on many random cases, against a second calculation that shares no code with the tool. No model.

Also: how much of the right list the search alone would show in its first 10, for the same question. That is what the ability adds, if the agent uses it rightly.
bin/py search_evals/check_tools.py [cases per state group]"""
import csv
import json
import math
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor

from provider_search import adapters
from provider_search.data import HOME, index_path, read_only
from provider_search.evals.large import ORDER, SIDE
from provider_search.evals.report import providers_of

LANGUAGES = ["Spanish", "Chinese", "Russian", "Vietnamese", "Arabic", "Korean", "French", "Hindi", "Tagalog", "Portuguese"]


def middles() -> dict[str, tuple[float, float]]:
    return {r[0]: (math.radians(float(r[1])), math.radians(float(r[2]))) for r in csv.reader(open(HOME / "zips.csv")) if r[0].isdigit()}


def far(a, b) -> float:
    """Spherical law of cosines, in miles."""
    return 3958.76 * math.acos(min(1, math.sin(a[0]) * math.sin(b[0]) + math.cos(a[0]) * math.cos(b[0]) * math.cos(a[1] - b[1])))


def one(job: tuple) -> list[tuple]:
    what, side, n, seed = job
    con, rng, at, out = read_only(index_path()), random.Random(f"{what}{side}{seed}"), middles(), []
    top = con.execute("select max(id) from records").fetchone()[0]
    while len(out) < n:
        r = con.execute("select * from records where id=?", (rng.randrange(1, top + 1),)).fetchone()
        if SIDE.get(r["state"]) != side or not r["specialties"] or r["zip"][:5] not in at:
            continue
        s = rng.choice(r["specialties"].split("; "))
        listed = lambda where, *v: con.execute(f"select * from records where id in (select record from specialties where specialty=?) and {where}", (s, *v)).fetchall()  # noqa: E731
        if what == "distance":
            z, miles = r["zip"][:5], rng.choice([2, 5, 10, 20])
            near = {k for k, p in at.items() if far(at[z], p) <= miles}
            edge = any(abs(far(at[z], p) - miles) < 0.02 for p in at.values())
            if edge:
                continue
            right = {x["provider"] for x in listed("1") if x["zip"][:5] in near}
            fields, text = {"specialty": s, "near_zip": z, "miles": miles}, f"{s} {z}"
        else:
            own = lambda t: (t or "") if ":" not in (t or "") else (m.group(1) if (m := re.search(r"Provider:(.*?)(?=Staff:|Interpreter:|$)", t)) else "")  # noqa: E731
            said = [x for x in LANGUAGES if re.search(rf"\b{x}\b", own(r["languages"]), re.I)]
            if not said:
                continue
            x = rng.choice(said)
            right = {y["provider"] for y in listed("state=? and city_key=?", r["state"], r["city_key"]) if re.search(rf"\b{x}\b", own(y["languages"]), re.I)}
            fields, text = {"specialty": s, "city": r["city"], "state": r["state"], "language": x}, f"{s} {x} {r['city']} {r['state']}"
        got = adapters.run_filter(con, fields, 5000)
        found = set(providers_of(con, adapters.run_search(con, text, 10, "better")))
        keys = {(p["npi"] or p["name"]) for p in got["providers"]}
        wanted = {(q["npi"] or q["name"]) for q in (con.execute("select npi, name from records where provider=? limit 1", (k,)).fetchone() for k in right)} if len(right) <= 5000 else None
        out.append((what, side, got["total"] == len(right) and (wanted is None or len(right) > got["shown"] or keys == wanted or not all(p["npi"] for p in got["providers"])), len(found & right) / min(10, len(right)), len(found & right) == len(right)))
    return out


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    with ProcessPoolExecutor(3) as pool:
        rows = [r for part in pool.map(one, [(w, s, n // 4, i) for w in ("distance", "language") for s in ("tune", "check") for i in range(4)]) for r in part]
    told = {}
    for w in ("distance", "language"):
        for s in ("tune", "check"):
            x = [r for r in rows if r[:2] == (w, s)]
            told[f"{w}, {s}"] = {"cases": len(x), "filter right": sum(r[2] for r in x), "right ones among the first 10 of the search": round(sum(r[3] for r in x) / len(x), 3), "search shows the whole list": round(sum(r[4] for r in x) / len(x), 3)}
    (HOME / "results/tools.json").write_text(json.dumps({"data": index_path().stem, **told}, indent=1))
    print(json.dumps(told, indent=1))
