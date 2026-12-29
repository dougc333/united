"""The Opus run split by what dc decides on: benefit and drug documents against reports and surveys, tables against figures.

    python opus_split.py ../planning/opus_next.csv
"""
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import opus_run as O
from config import HOME

BENEFIT = re.compile(r"specialty-pharmacy-vendor|prior-auth|pa-medicaid|surest|ny-shop|dental_product|hsa-guidelines|ny-ep2|ms-er-diversion", re.I)
REPORT = re.compile(r"report|white.?paper|survey|facts-and-figures|cff|allstatesum|caregiving|nhsr|alcohol-cancer|surgeon-general|wef_|ebook|cri_wp|thought-leadership|cfpb|ecec|2001459|technical-notes", re.I)
KINDS = {l.rstrip("\n").split("\t")[3]: l.split("\t")[0] for l in open(HOME / "planning/batch2_kinds.tsv")}


def group(rel):
    name = rel.split("/")[-1]
    k = KINDS.get(rel, "other")
    if k != "other" and not re.search(r"costmgmt|HSA_Consid|Minutes", name) or BENEFIT.search(name):
        return "benefit and drug documents"
    return "reports and surveys" if REPORT.search(name) or re.search(r"costmgmt|HSA_Consid", name) else "other documents"


def pages(file):
    for r in O.pages_of(file):
        got = O.result(r["folder"], Path(r["rel_path"]).stem, r["page"])
        if not got:
            continue
        status, tries, i = got
        f = r["folder"] / "figures/check.json"
        figs = json.loads(f.read_text()) if f.exists() else []
        first, last = O.problems(tries[0])[0], O.problems(tries[i])[0]
        boxes = [x["box"] for x in figs if x["state"] == "converted"]
        # an error of a part that the figure step has made anew is gone if that figure's own check found nothing serious
        by_id = {b["id"]: b for b in tries[i]["blocks"]}
        inside = lambda b: b and b.get("box") and any(g[0] <= (b["box"][0] + b["box"][2]) / 2 <= g[2] and g[1] <= (b["box"][1] + b["box"][3]) / 2 <= g[3] for g in boxes)  # noqa: E731
        left = [x for x in last if not (inside(by_id.get(x.get("block"))) or boxes and re.search(r"\b(chart|line|bar|plot|trend|map)", x["why"], re.I))]
        tok = sum(t["tokens"]["in"] + t["judge_tokens"]["in"] + 5 * (t["tokens"]["out"] + t["judge_tokens"]["out"]) for t in tries)
        ftok = 0
        for t in (r["folder"] / "figures").glob("figure-*/try-*.json"):
            ftok += sum(u["in"] + 5 * u["out"] for u in json.loads(t.read_text())["tokens"].values())
        yield {**r, "group": group(r["rel_path"]), "table": any(b["type"] == "table" for b in tries[i]["blocks"]), "figs": figs, "first": first, "last": last, "left": left, "status": status, "tok": tok, "ftok": ftok}


if __name__ == "__main__":
    rows, per = list(pages(sys.argv[1])), defaultdict(Counter)
    for r in rows:
        what = "with a figure" if any(f["state"] != "diagram" for f in r["figs"]) else "with a table" if r["table"] else "text only"
        for k in ((r["group"], what), (r["group"], "all"), ("all", "all")):
            per[k].update(pages=1, first=bool(r["first"]), corrected=bool(r["last"]), left=bool(r["left"]), tokens=r["tok"] + r["ftok"])
    whole = per["all", "all"]["tokens"]
    for k, c in sorted(per.items()):
        print(k, {**c, "tokens": f"{c['tokens'] / whole:.0%}"})
    print("figures", {g: dict(Counter(f["state"] for r in rows if r["group"] == g for f in r["figs"])) for g in {r["group"] for r in rows}})
    print("other documents:", sorted({r["rel_path"].split("/")[-1][:40] for r in rows if r["group"] == "other documents"}))
    for r in rows:
        for x in r["left"]:
            print("LEFT", r["folder"].parent.name[:50], r["page"], x["question"], x["why"])
    print("status not clean without serious:", [(r["folder"].parent.name[:40], r["page"]) for r in rows if r["status"] == "needs a person" and not r["last"]])
