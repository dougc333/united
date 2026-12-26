"""What was not read, and why -> out/not_read.csv: whole documents without rows, and single pages of read documents that could still hold drugs."""
import csv, json, re
from collections import Counter
from pathlib import Path
import extract
HERE = Path(__file__).resolve().parent
MED = re.compile(r"\d\s?(?:mg|mcg|ml|gm|%)\b", re.I)
out, taken = [], dict(extract.documents())
def why(p):
    if re.search(r"-ES\b|Spanish|_ES\b|-es\.pdf", p, re.I): return "not English"
    if re.search(r"Pharmacy-Directory", p, re.I): return "pharmacy directory, not a drug list"
    if re.search(r"reimbursement", p, re.I): return "claim form, not a drug list"
    if re.search(r"Updates?[-_ ]|PDL-Update|update-summary|Member-Summaries|Tracker", p, re.I): return "notice of changes to a list, not a list"
for l in open(HERE / "out/survey.jsonl"):
    r = json.loads(l)
    if "error" in r: out.append(("document", r["path"], "", "could not be opened")); continue
    if r["path"] in taken: continue
    st = sum(s["strengths"] > 5 for s in r["sample"])
    if r["es"] > r["en"]:
        if extract.NAMES.search(r["path"]) or st > 1: out.append(("document", r["path"], r["pages"], "not English"))
    elif extract.NAMES.search(r["path"]): out.append(("document", r["path"], r["pages"], why(r["path"]) or "left out by its name"))
    elif st > 1: out.append(("document", r["path"], r["pages"], "names doses, but its path is no drug list's"))
for p, n in taken.items():
    f = HERE / "out/rows" / (extract.slug(p) + ".jsonl")
    if not f.exists(): out.append(("document", p, n, "no output")); continue
    P = [json.loads(l) for l in open(f)][1:]
    if not any(q["rows"] for q in P): out.append(("document", p, n, "leaflet or other design: no table the reader knows")); continue
    first = min(q["page"] for q in P if q["rows"]); last = max(q["page"] for q in P if q["rows"])
    for q in P:
        if q["kind"] == "error" or (q["kind"] == "other" and (first < q["page"] < last or q["problems"]) and q["chars"] > 150): out.append(("page", p, q["page"], "; ".join(q["problems"]) or "page between list pages without a known table"))
with open(HERE / "out/not_read.csv", "w", newline="") as h: w = csv.writer(h); w.writerow(["what", "path", "pages or page", "reason"]); w.writerows(out)
c = Counter((o[0], o[3]) for o in out); print(*c.most_common(), sep="\n")
if __name__ == "__main__":
    for o in out:
        if o[0] == "page" or "its path" in o[3] or "left out" in o[3]: print(o[1].split("/")[-1][:70], o[2], o[3][:70])
