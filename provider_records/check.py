"""Compares records with the listings they were made from and with the PDF pages, the largest ones included.

    bin/py provider_records/check.py 30"""
import json
import random
import re
import sqlite3
import sys
from pathlib import Path

import pypdfium2 as pdfium

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "providers")]
from build import OUT, ROOT, digits, words  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 30
db = sqlite3.connect(f"file:{HERE / 'providers.db'}?mode=ro", uri=True)
db.row_factory = sqlite3.Row
runs = {r: sqlite3.connect(f"file:{OUT / r / 'providers.db'}?mode=ro", uri=True) for r in json.loads((HERE / "report.json").read_text())["runs"]}
rnd = random.Random(20261226)
big = [r[0] for r in db.execute("select id from providers order by listings desc limit 5")] + [r[0] for r in db.execute("select id from providers where kind='person' order by listings desc limit 3")]
top = db.execute("select max(id) from providers").fetchone()[0]
joined = [r[0] for r in db.execute("select distinct provider from listings where matched='provider id' and provider in (select id from providers where has_npi=1) limit 4000")]
ids = big + rnd.sample(joined, 5) + rnd.sample(range(1, top + 1), N - len(big) - 5)
bad = 0
for i in ids:
    p, L = db.execute("select * from providers where id=?", (i,)).fetchone(), db.execute("select l.*, d.path from listings l join documents d on d.id=l.document where provider=?", (i,)).fetchall()
    wrong = []
    if p["npi"]:                                             # every usable listing with this NPI is in the record, and none with another NPI
        there = sum(d.execute("select count(*) from rows where npi=? and problems=''", (p["npi"],)).fetchone()[0] for d in runs.values())
        here = sum(x["matched"] == "npi" for x in L)
        if there != here:
            wrong.append(f"{there} listings with the NPI, {here} in the record")
    if len(L) != p["listings"] or len({x["office"] for x in L}) != p["offices"] or len({x["document"] for x in L}) != p["documents"]:
        wrong.append("counts differ")
    back = []
    phones, pages = {digits(x) for x in json.loads(p["phones"])}, 0
    for x in rnd.sample(L, min(4, len(L))):                  # the page itself, read by the other PDF reader
        r = runs[x["run"]].execute("select npi, name, address, zip, phone from rows where id=?", (x["row"],)).fetchone()
        pdf = pdfium.PdfDocument(str(ROOT / x["path"]))
        text = " ".join(pdf[k].get_textpage().get_text_range() for k in range(max(0, x["page"] - 2), min(len(pdf), x["page"] + 1)))
        if r[0] and r[0] not in re.sub(r"\D", "", text):        # a long list of offices: name and NPI stand on an earlier page, and no other NPI may stand between
            for k in range(x["page"] - 3, max(-1, x["page"] - 160), -1):
                before = pdf[k].get_textpage().get_text_range()
                if re.search(r"NPI\s*[#:]\s*\d{10}", before):
                    text += " " + before
                    last = re.findall(r"NPI\s*[#:]\s*(\d{10})", before)
                    back.append(x["page"] - 1 - k)
                    if last[-1] != r[0]:
                        wrong.append(f"the last NPI before page {x['page']} of {x['path'].split('/')[-1]} is {last[-1]}")
                    break
        flat, nums = re.sub(r"\W", "", text.lower()), re.sub(r"\D", "", text)
        pages += 1
        o = db.execute("select address, zip from offices where id=?", (x["office"],)).fetchone()
        for what, ok in (("npi", not r[0] or r[0] in nums), ("name", all(w in flat for w in words(r[1]))), ("street", re.sub(r"\W", "", r[2].lower())[:12] in flat), ("phone", digits(r[4]) in nums),
                         ("office", re.sub(r"\W", "", o["zip"])[:5] == re.sub(r"\W", "", r[3])[:5]), ("phone list", not r[4] or digits(r[4]) in phones)):
            if not ok:
                wrong.append(f"{what} on page {x['page']} of {x['path'].split('/')[-1]}")
    bad += bool(wrong)
    print(f"{'WRONG' if wrong else 'ok   '} {p['npi'] or 'no NPI':10} {p['name'][:44]:44} {p['listings']:5} listings {p['offices']:4} offices {p['documents']:3} documents, {pages} pages looked at{', name up to ' + str(max(back)) + ' pages earlier' if back else ''} {'; '.join(wrong)[:200]}")
print(f"{len(ids) - bad} of {len(ids)} right")
