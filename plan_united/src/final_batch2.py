"""One list of all pages of batch 2: who read each page, whether it is finished, and where it is. Unread drafts get a note at the top of their page.

    python final_batch2.py          writes planning/batch2_final.csv
    python final_batch2.py --mark   also puts the note into page.html and check.json of every unread draft (once; nothing else changes)
"""
import csv
import json
import sqlite3
import sys
from collections import Counter

from config import HOME

read = lambda n: list(csv.DictReader(open(HOME / "planning" / n, encoding="utf-8-sig")))  # noqa: E731
NOTE = '<p id="unread-draft" style="background:#fdecea;border:1px solid #b42318;color:#7a1710;padding:8px 12px;font:14px sans-serif">Draft: failed the checks, not read by a model. Don\'t use it as a finished page.</p>'


def main():
    hard = {(r["rel_path"], int(r["page"])): r for r in read("hard_pages.csv")}
    keep = {i for i, a in json.loads((HOME.parent / "united/opus_review/answers.json").read_text()).items() if a.get("answer") == "keep"}
    out = []
    for d, p, r, s in sqlite3.connect(f"file:{HOME / 'out_batch2/run.db'}?mode=ro", uri=True).execute("select document,page,rel_path,status from pages order by rel_path,page"):
        code, opus = HOME / f"out_batch2/{d}/page-{p:03d}", HOME / f"out_opus/{d}/page-{p:03d}"
        h, folder = hard.get((r, p), {}), code
        if (opus / "check.json").exists() and (opus / "blocks.json").exists():
            c = json.loads((opus / "check.json").read_text())
            who, folder = "Opus", opus / "figures" if (opus / "figures/page.html").exists() else opus
            state = "finished" if c.get("status") != "needs a person" else "finished, with a remark of the checker or the word check"
        elif s == "passed by code":
            who, state = "code", "finished"
        elif f"{d}--{p}" in keep:
            who, state = "code", "finished, the person said the draft is fine"
        else:
            who, state = "code", "draft, failed the checks"
        out.append({"rel_path": r, "page": p, "document": d, "read_by": who, "state": state, "language": h.get("language", ""), "why_not_read": "" if not state.startswith("draft") else h.get("why") if h.get("go") == "no" else "not chosen for Opus", "copy": h.get("copy", ""), "folder": str(folder.relative_to(HOME))})
    # a page that is identical in picture and words to a finished page takes its reading
    at, first = {(x["rel_path"], x["page"]): x for x in out}, {(c["rel_path"], int(c["page"])): (c["read_rel_path"], int(c["read_page"])) for c in read("same_pages.csv") if c["kind"] == "same"}
    wrong = {(w["rel_path"], int(w["page"])) for w in read("passed_but_wrong.csv")}
    for x in out:
        k = x["rel_path"], x["page"]
        if not x["state"].startswith("draft"):
            continue
        o = at.get(first.get(k))
        if o and o is not x and o["read_by"] in ("Opus", "code") and o["state"].startswith("finished"):
            x.update(read_by=f"copy of a page read by {o['read_by']}", state=o["state"], why_not_read="", folder=o["folder"])
        elif x["page"] == 8 and x["rel_path"].endswith("UHC%20Welcome%20-%20without%20Rx%20(ASO).pdf"):
            x.update(state="left out", why_not_read="only a photo, no words (seen by eye; Opus also found nothing to read)")
        elif k not in hard and k not in wrong:
            x.update(state="left out", why_not_read="language notice, cover, blank page or notice in many languages")
        elif hard.get(k, {}).get("directory") == "yes":
            x.update(why_not_read="address list")
        elif k in hard and hard[k]["language"] != "English":
            x.update(why_not_read="not in English" if hard[k]["language"] in ("Spanish", "other") else "language mixed or unclear")
        elif hard.get(k, {}).get("copy") in ("same", "parts"):
            x.update(why_not_read="copy of a page that is a draft itself, or differs in a few words")
        else:
            x.update(why_not_read="not chosen for Opus")
    with open(HOME / "planning/batch2_final.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, out[0])
        w.writeheader()
        w.writerows(out)
    print(len(out))
    for k, n in Counter((x["read_by"], x["state"], x["why_not_read"]) for x in out).most_common():
        print(n, k)
    drafts = [x for x in out if x["state"].startswith("draft")]
    if "--mark" in sys.argv:
        n = 0
        for x in drafts:
            f, c = HOME / x["folder"] / "page.html", HOME / x["folder"] / "check.json"
            t = f.read_text(encoding="utf-8")
            if "unread-draft" not in t and "<body>" in t:
                f.write_text(t.replace("<body>", "<body>" + NOTE, 1), encoding="utf-8")
                n += 1
            v = json.loads(c.read_text())
            if not v.get("draft"):
                c.write_text(json.dumps({**v, "draft": "failed the checks, not read by a model"}, ensure_ascii=False))
        print("marked", n, "of", len(drafts))


if __name__ == "__main__":
    main()
