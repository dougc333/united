"""Phone numbers and NPIs in every form people write, given to the search tool and to the exact tools. No model.   bin/py search_evals/check_numbers.py [numbers per form]

Right for a full number: the search and the filter give exactly the providers with that number. For the last 7 digits: every provider with them, or a question for the area code.
One wrong digit must find nobody, unless the changed number belongs to somebody itself; then only those."""
import json
import random
import sys
from collections import defaultdict

from provider_search.agent.tools import provider_tools, run_tool
from provider_search.data import HOME, index_path, read_only

PHONE = {"plain digits": "{a}{b}{c}", "dashes": "{a}-{b}-{c}", "dots": "{a}.{b}.{c}", "spaces": "{a} {b} {c}", "brackets": "({a}) {b}-{c}", "brackets, no space": "({a}){b}-{c}", "slash": "{a}/{b}-{c}", "+1 in front": "+1 {a} {b} {c}", "+1 joined": "+1{a}{b}{c}", "1- in front": "1-{a}-{b}-{c}",
         "1 joined": "1{a}{b}{c}", "1 and brackets": "1 ({a}) {b}-{c}", "extension x": "{a}-{b}-{c} x204", "extension ext.": "({a}) {b}-{c} ext. 12", "spaces around dashes": "{a} - {b} - {c}", "long dash": "{a}–{b}–{c}", "odd spaces": "{a}{b} {c}", "spaces in pairs": "{a} {b} {c0} {c1}",
         "digit by digit": "{every}", "last 7, dash": "{b}-{c}", "last 7, plain": "{b}{c}", "one digit wrong": "{wrong}"}
NPI = {"plain digits": "{n}", "spaces 4-3-3": "{n0} {n1} {n2}", "dashes 4-3-3": "{n0}-{n1}-{n2}", "dashes 3-3-4": "{m0}-{m1}-{m2}", "spaces 3-3-4": "{m0} {m1} {m2}", "digit by digit": "{every}", "NPI# in front": "NPI#{n}", "one digit wrong": "{wrong}"}


def parts(n: str, rng: random.Random) -> dict:
    i = rng.randrange(3, 10)
    wrong = n[:i] + str((int(n[i]) + rng.randrange(1, 10)) % 10) + n[i + 1:]
    return {"a": n[:3], "b": n[3:6], "c": n[6:], "c0": n[6:8], "c1": n[8:], "every": " ".join(n), "wrong": wrong, "n": n, "n0": n[:4], "n1": n[4:7], "n2": n[7:], "m0": n[:3], "m1": n[3:6], "m2": n[6:]}


def main(size: int) -> dict:
    con, rng, told = read_only(index_path()), random.Random(17), {}
    con.execute("create temp table last7 as select substr(phone,4) seven, phone, record from phones")
    con.execute("create index temp.l7 on last7(seven)")
    top = con.execute("select max(id) from records").fetchone()[0]
    tools = provider_tools(con)
    holders = lambda where, v: {r[0] for r in con.execute(f"select distinct provider from records where id in ({where})", (v,))}  # noqa: E731
    by_phone = lambda p: holders("select record from phones where phone=?", p)  # noqa: E731
    for what, forms in (("phone", PHONE), ("NPI", NPI)):
        for form, pattern in forms.items():
            got = defaultdict(int)
            n = 0
            while n < size:
                r = con.execute("select * from records where id=?", (rng.randrange(1, top + 1),)).fetchone()
                number = (r["phones"].split() or [""])[0] if what == "phone" else r["npi"]
                if len(number) != 10 or not r["npi"]:
                    continue
                p = parts(number, rng)
                text = pattern.format(**p)
                right = holders("select record from last7 where seven=?", number[3:]) if form.startswith("last 7") else by_phone(p["wrong"] if form == "one digit wrong" else number) if what == "phone" else holders("select id from records where npi=?", p["wrong"] if form == "one digit wrong" else number)
                n += 1
                sentence = f"who has {'the number' if what == 'phone' else 'NPI'} {text} in the directory"
                calls = {"search": ("search_providers", {"text": text, "limit": 50}), "search, in a sentence": ("search_providers", {"text": sentence, "limit": 50}),
                         "exact tool": ("filter_providers", {"phone": text, "limit": 500}) if what == "phone" else ("get_provider", {"npi": text})}
                for name, (tool, args) in calls.items():
                    status, out = run_tool(tools, tool, args)
                    shown = {(m.split(" | ")[0].removeprefix("NPI "), m.split(" | ")[1]) for m in out.splitlines() if m.startswith("NPI ") and " | " in m}
                    mine = lambda k: con.execute("select npi, name from records where provider=? limit 1", (k,)).fetchone()  # noqa: E731
                    npis = {x[0] for x in shown if x[0] != "not printed"}
                    wanted = {mine(k)["npi"] for k in list(right)[:60]} - {""}
                    extra = npis - {mine(k)["npi"] for k in right}
                    asks = "area code" in out
                    ok = not extra and (asks or bool(shown) == bool(right)) and (asks or len(right) > 40 or wanted <= npis)
                    got[name] += ok
                    got[name + ", someone else shown"] += bool(extra)
            told[f"{what}: {form}"] = {"n": size, **{k: v for k, v in got.items() if v or not k.endswith("shown")}}
    return told


if __name__ == "__main__":
    out = main(int(sys.argv[1]) if len(sys.argv) > 1 else 40)
    (HOME / "results/numbers.json").write_text(json.dumps({"data": index_path().stem, "forms": out}, indent=1))
    for k, v in out.items():
        print(f"{k:32}", {a: b for a, b in v.items() if a != "n"})
