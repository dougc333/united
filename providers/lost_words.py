"""Every word of a page against the rows, without any of the reader's filters: which printed words are in no field?

    bin/py providers/lost_words.py v3-all 600

The words come from pdfium straight from the page, nothing left out. A page's rows are its own and those of the page before (a row can go on over
the page end) and after (a heading at the bottom). What remains is counted by word and by page. The 300 test pages are left out."""
import gzip
import json
import random
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pypdfium2 as pdfium

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps  # noqa: E402

LABELS = set("group name provider id npi hours web address ages treated language languages spoken staff interpreter hospital affiliations areas of expertise state license medical telemedicine "
             "telehealth cultural competency after phone fax email accepting new patients genders website symbols".split())


def tokens(t: str) -> list:
    return re.findall(r"[^\W_]{2,}", t.lower().replace("\u00ad", "").replace("\ufffe", ""))


def look(job):
    path, nums = job
    with gzip.open(steps.file_of(RUN, path), "rt") as h:
        d = json.load(h)
    pdf, by, foot, out = pdfium.PdfDocument(str(steps.ROOT / path)), defaultdict(list), {c["page"]: c.get("foot", 0) for c in d["checks"]}, []
    kind = {c["page"]: c["kind"] for c in d["checks"]}
    for r in d["rows"]:
        by[r["page"]].append(r)
    for n in nums:
        page = pdf[n - 1]
        words = Counter(tokens(page.get_textpage().get_text_range()))
        text = json.dumps([[v for k, v in r.items() if k not in ("seen", "layout")] for k in (n - 1, n, n + 1) for r in by[k]], ensure_ascii=False) + " " + (d.get("feet", [""])[foot.get(n, 0)] if d.get("feet") else "")
        have = Counter(tokens(text))
        glued = re.sub(r"[^\w]", "", text.lower())                       # words cut by a line end are whole in the rows
        lost = [w for w, k in words.items() if w not in have and w not in LABELS and w not in glued]
        out.append((path, n, kind.get(n, "not read"), len(by[n]), sum(words.values()), lost))
    return out


RUN = sys.argv[1] if len(sys.argv) > 1 else "v3-all"
if __name__ == "__main__":
    test = {(t["path"], t["page"]) for t in json.loads((steps.HERE if hasattr(steps, "HERE") else Path(__file__).resolve().parent).joinpath("score/sets.json").read_text())["test"]}
    rnd, jobs = random.Random(7), defaultdict(list)
    files = [json.load(gzip.open(f, "rt")) for f in ()]
    layouts = json.loads((steps.OUT / RUN.replace("-all", "") / "layouts.json").read_text())
    docs = steps.documents()
    pages = [(g["path"], n) for g in layouts if steps.file_of(RUN, g["path"]).exists() for n in docs[g["path"]] if (g["path"], n) not in test]
    for p, n in rnd.sample(pages, int(sys.argv[2]) if len(sys.argv) > 2 else 600):
        jobs[p].append(n)
    seen, kinds, worst, total, gone = Counter(), Counter(), [], 0, 0
    where = {}
    with ProcessPoolExecutor(3) as ex:
        for res in ex.map(look, jobs.items()):
            for path, n, kind, rows, words, lost in res:
                kinds[kind] += 1
                if kind == "list":
                    total, gone = total + words, gone + len(lost)
                    for w in lost:
                        seen[w] += 1
                        where.setdefault(w, (path.split("/")[-1], n))
                    worst.append((len(lost), path.split("/")[-1], n, rows, lost[:14]))
                elif words > 60 and kind != "index":
                    worst.append((len(lost), path.split("/")[-1], n, kind, lost[:14]))
    print(dict(kinds), f"list pages: {gone} of {total} words are in no field ({gone / max(total, 1):.3%})")
    print("words on most pages:", [(w, k, where[w]) for w, k in seen.most_common(25)])
    for w in sorted(worst, reverse=True)[:25]:
        print(w)
