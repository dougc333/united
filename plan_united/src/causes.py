"""Why a hard page is hard: one main cause and all causes, from the flags the code stored. No model.

    python causes.py      -> planning/hard_causes.csv, and the counts
"""
import csv
import re
import sqlite3
from collections import Counter

from config import HOME

# in this order the first one that fits is the main cause: without good stored text nothing else on the page can be right
CAUSES = [("scan", r"\bscan\b|no text"), ("garbled", r"garbled letters|two scripts"), ("letters", r"broken into letters"),
          ("cell", r"stands at row|separate lists|cut in two"),
          ("joined", r"a drawn line splits|holds two columns|holds (?:about )?\d+ rows|one cell holds the amounts|only part of a table"),
          ("table words", r"words could be found|missing from it|table: no words"),
          ("amount", r"apart from its text"), ("words", r"words missing|words added")]

# in plain words, for reports and for the review website; what the 12 looked at for each cause showed is in the second part
LABELS = {"joined": ("Table: rows or columns joined", "In a table, the draft put separate rows or columns together, or cut one apart."),
          "cell": ("Table: value in the wrong place", "In a table, a value or heading stands in a different cell than in the PDF."),
          "table words": ("Table: text repeated or lost", "The draft repeats or loses words of a table."),
          "amount": ("Chart or infographic", "A number is read apart from the label it belongs to. Mostly charts and infographics."),
          "scan": ("Large picture or scan", "A picture covers much of the page. The page may be a real scan, or the draft may be fine."),
          "garbled": ("Garbled letters", "The PDF stores wrong letters for what is printed."),
          "letters": ("Label in spaced letters", "A label is stored letter by letter. Most of these pages also have a chart."),
          "words": ("Text repeated or missing", "Words outside the tables are repeated, missing or invented."),
          "other": ("Other", "The code's check found another problem.")}


def causes(why):
    return [n for n, rx in CAUSES if re.search(rx, why)] or ["other"]


def stored():
    db = sqlite3.connect(f"file:{HOME / 'out_batch2/run.db'}?mode=ro", uri=True)
    return {(r, p): (d, w) for r, p, d, w in db.execute("select rel_path,page,document,why from pages")}


if __name__ == "__main__":
    import opus_run
    full, out = stored(), []
    for r in opus_run.pool():
        doc, why = full[r["rel_path"], int(r["page"])]
        c = causes(why)
        out.append({"rel_path": r["rel_path"], "page": r["page"], "document": doc, "why_hard": LABELS[c[0]][0], "all_causes": "; ".join(LABELS[x][0] for x in c), "main": c[0], "all": "; ".join(c), "why": why})
    with open(HOME / "planning/hard_causes.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, out[0])
        w.writeheader()
        w.writerows(out)
    print(len(out), Counter(r["main"] for r in out).most_common())
    print("any", Counter(c for r in out for c in r["all"].split("; ")).most_common(), "more than one", sum("; " in r["all"] for r in out))
