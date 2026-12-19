"""Build category-profile.html: a static page that profiles the PDF corpus by document category.

Reads group-*/files.csv (read-only), never moves or edits PDFs. Provider directories are
shown as their own category, merged across the layout-specific groups (26, 27, 39, 48).
Run:  python build_category_profile.py
"""
import csv
import glob
import json
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
LAYOUT = r"-(single-column-text|two-column-text|graphic-heavy|table-heavy|fillable-form|scanned-image-only)$"
PATH_HINT = re.compile(r"providerdirectory|provider-directory|findaprovider|findadentist|findavision", re.I)


def load_docs():
    docs = []
    for g in sorted(glob.glob(os.path.join(ROOT, "group-*"))):
        gname = os.path.basename(g)
        m = re.match(r"group-(\d+)-(.*)", gname)
        gid, rest = m.group(1), m.group(2)
        lay = re.search(LAYOUT, rest)
        cat = re.sub(LAYOUT, "", rest)
        layout = lay.group(1) if lay else "mixed"
        with open(os.path.join(g, "files.csv")) as fh:
            for r in csv.DictReader(fh):
                docs.append(dict(p=r["path"], n=int(r["pages"] or 0), g=gid, c=cat, l=layout,
                                 x=float(r.get("complexity_score") or 0), pr=r.get("producer", "")))
    return docs


def main():
    docs = load_docs()
    in_pd = {d["p"] for d in docs if d["c"] == "provider-directory"}
    all_pdfs = subprocess.run(["find", "pdfs", "-iname", "*.pdf"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    hinted = {p for p in all_pdfs if PATH_HINT.search(p)}
    known = {d["p"]: d for d in docs}
    review = dict(
        path_only=[dict(p=p, n=known[p]["n"] if p in known else None, c=known[p]["c"] if p in known else "(not in a group)")
                   for p in sorted(hinted - in_pd)],
        group_only=[dict(p=p, n=known[p]["n"], c="provider-directory") for p in sorted(in_pd - hinted)],
    )
    data = dict(docs=docs, review=review)
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    tpl = open(os.path.join(ROOT, "category_profile_template.html")).read()
    open(os.path.join(ROOT, "category-profile.html"), "w").write(tpl.replace("__DATA__", blob))
    print("docs", len(docs), "path-only", len(review["path_only"]), "group-only", len(review["group_only"]))


if __name__ == "__main__":
    main()
