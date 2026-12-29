"""The hard pages outside the 300: those of benefit and drug documents go to Opus, the others keep their drafts (the person's choice of 2026-12-25).

    python opus_rest.py   writes planning/opus_benefit.csv, opus_benefit_figures.csv and unread_drafts.csv
"""
import csv
import sqlite3
from collections import Counter

from config import HOME
from opus_plan import figure_step
from opus_split import group

read = lambda n: list(csv.DictReader(open(HOME / "planning" / n, encoding="utf-8-sig")))  # noqa: E731


def write(name, rows, heads):
    with open(HOME / "planning" / name, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, heads)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    if (HOME / "planning/opus_benefit.csv").exists():
        raise SystemExit("made already, it stays as it is")
    status = {(r, str(p)): s for r, p, s in sqlite3.connect(f"file:{HOME / 'out_batch2/run.db'}?mode=ro", uri=True).execute("select rel_path,page,status from pages")}
    full = {(r["rel_path"], r["page"]): r for r in read("hard_pages.csv")}
    drawn = {(r["rel_path"], r["page"]) for r in read("opus_sample_300.csv")}
    go, stay = [], []
    for h in read("hard_causes.csv"):
        k = h["rel_path"], h["page"]
        if k in drawn or status[k] != "for the model":
            continue
        if group(h["rel_path"]) == "benefit and drug documents":
            why = figure_step(h["all"].split("; "), {})
            go.append({**full[k], "figure_step": "yes" if why else "", "figure_why": why, "note": ""})
        else:
            stay.append({"rel_path": k[0], "page": k[1], "document": h["document"], "group": group(h["rel_path"]), "status": "draft, failed the checks, not read by a model", "why": h["why"]})
    write("opus_benefit.csv", go, go[0])
    write("opus_benefit_figures.csv", [r for r in go if r["figure_step"]], go[0])
    write("unread_drafts.csv", stay, stay[0])
    print(len(go), "to Opus,", sum(r["figure_step"] == "yes" for r in go), "with the figure step;", len(stay), "stay drafts", Counter(r["group"] for r in stay))
    print(Counter(r["rel_path"].split("/")[-1][:50] for r in go).most_common(25))
