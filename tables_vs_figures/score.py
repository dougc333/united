"""The rules against the labels in labels.jsonl.   python score.py          pages the rules may learn from, with every miss
                                                  python score.py --test   the pages kept aside: totals only"""
import collections, json, sys
from multiprocessing import Pool
import pymupdf
from pick import HERE, UNITED
from rules import look
def run(x):
    pymupdf.TOOLS.mupdf_display_errors(False)
    with pymupdf.open(UNITED / x["rel"]) as d: return look(d[x["page"] - 1])
if __name__ == "__main__":
    test = "--test" in sys.argv; lab = {}
    if (HERE / "labels.jsonl").exists():
        for l in (HERE / "labels.jsonl").read_text().splitlines(): x = json.loads(l); lab[x["id"]] = x["label"]
    pages = [x for x in json.loads((HERE / "pages.json").read_text()) if x["test"] == test]
    with Pool(6) as pool: now = pool.map(run, pages)
    if "--list" in sys.argv: [print(x["id"], r["label"], r["doubt"], x["rel"].split("/")[-1][:50], x["page"], [y["why"] for y in r["regions"]][:3]) for x, r in zip(pages, now)]; sys.exit()
    c = collections.Counter()
    for x, r in zip(pages, now):
        t = lab.get(x["id"])
        if t in (None, "skip"): continue
        c["n"] += 1; c["same"] += t == r["label"]
        for k in ("table", "figure"): c[k, t in (k, "both"), r["label"] in (k, "both")] += 1
        if not test and t != r["label"]: print(x["id"], "person:", t, "| rules:", r["label"], x["rel"].split("/")[-1][:50], x["page"], [y["why"] for y in r["regions"]][:3])
    print(c["same"], "of", c["n"], "the same"); [print(k, "found", c[k, True, True], "of", c[k, True, True] + c[k, True, False], "with", c[k, False, True], "false alarms") for k in ("table", "figure")]
