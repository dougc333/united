"""Choose the pages to label: about 50 English United documents, 3 pages each. Writes pages.json and img/.   python pick.py
Half the documents are drawn at random (these measure the rules fairly); half are where the rules are least sure.
About half of the random documents are the test set: their labels are only ever used to score, never to change the rules."""
import collections, json, random, re, sqlite3, sys
from multiprocessing import Pool
from pathlib import Path
import pymupdf
from rules import look
HERE, UNITED = Path(__file__).parent, Path("/Users/dc/united")
EN, ES = set("the and of to for your you is with are or".split()), set("de la el los para su con que en las".split())
OTHER = re.compile(r"[-_](ES|SP|SPA|VT|VI|RU|CH|CN|ZH|KO|AR|HT|HMG|SO|PT|FR|TL|NE|MY|SW)[-_.]|/es/|/other/|spanish|espanol", re.I)

def family(r):  # the same flyer or drug list for another state or year counts as one family
    n = re.sub(r"%20", " ", r.split("/")[-1].lower()); n = re.sub(r"\d+|\b(january|jan|feb|march|may|june|july|sept|oct|nov|winter|spring|summer|fall)\b", "", n)
    return re.sub(r"[^a-z]+", " ", re.sub(r"(^|[-_ ])[a-z]{2}(?=[-_ .])", " ", n)).strip()

def scan(job):
    rel, pages = job; pymupdf.TOOLS.mupdf_display_errors(False); out = []
    try:
        with pymupdf.open(UNITED / rel) as d:
            w = [x.lower() for p in pages for x in d[p - 1].get_text().split()]
            if len(w) < 30 or sum(x in EN for x in w) < max(.05 * len(w), 2 * sum(x in ES for x in w)): return rel, []
            for p in pages:
                w = [x.lower() for x in d[p - 1].get_text().split()]
                if len(w) >= 30 and sum(x in EN for x in w) < max(.05 * len(w), 2 * sum(x in ES for x in w)) and sum(ord(c) > 0x24F and c.isalpha() for c in "".join(w)) + 9 * sum(x in ES for x in w) > 40: continue  # a page in another language
                r = look(d[p - 1])
                if r["words"] >= 8 or r["pics"] > .1: out.append(dict(r, rel=rel, page=p, of=len(d)))
    except Exception as e: print("skipped", rel[-60:], repr(e)[:80])
    return rel, out

def picture(x):
    with pymupdf.open(UNITED / x["rel"]) as d:
        p = d[x["page"] - 1]; z = min(1500 / p.rect.width, 2000 / p.rect.height)
        p.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False).save(HERE / "img" / f"{x['id']}.jpg", jpg_quality=82)
        z = 220 / max(p.rect.width, p.rect.height)
        p.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False).save(HERE / "img" / f"{x['id']}s.jpg", jpg_quality=75)

if __name__ == "__main__":
    if (HERE / "labels.jsonl").exists(): sys.exit("labels.jsonl exists: choosing again would orphan those labels")
    rnd = random.Random(7); db = sqlite3.connect("file:/Users/dc/united/rsi/data/corpus.db?mode=ro", uri=True); docs = collections.defaultdict(list)
    for r, p in db.execute("select rel_path,page_num from canonical_pages c join documents d using(doc_id,rel_path) where is_canonical_doc=1 and d.error is null and route_category<>'provider_directory'"):
        docs[r].append(p)
    names = sorted(r for r in docs if not OTHER.search(r) and (UNITED / r).exists()); rnd.shuffle(names)
    jobs = [(r, sorted(rnd.sample(docs[r], min(5, len(docs[r]))))) for r in names[:380]]
    with Pool(7) as pool: found = [x for x in pool.imap(scan, jobs, chunksize=4) if x[1]]
    print(len(names), "English-named documents;", len(found), "read")
    fam, chosen = collections.Counter(), []
    def take(rel, pages, why):
        fam[family(rel)] += 1; test = why == "random" and n % 2 == 0
        for x in pages: chosen.append(dict(x, why=why, test=test))
    n = 0
    for rel, pages in found:
        if n < 34 and fam[family(rel)] < 2: take(rel, rnd.sample(pages, min(3, len(pages))), "random"); n += 1
    used = {x["rel"] for x in chosen}; n = 0
    for rel, pages in sorted((f for f in found if f[0] not in used), key=lambda f: -max(x["doubt"] for x in f[1]) - .3 * (len({x["label"] for x in f[1]}) > 1) - rnd.random() * .3):
        if n < 24 and fam[family(rel)] < 1: take(rel, sorted(pages, key=lambda x: -x["doubt"])[:3], "doubtful"); n += 1
    for i, x in enumerate(chosen): x["id"] = f"p{i:03d}"
    hard = sorted((x for x in chosen if x["why"] == "doubtful"), key=lambda x: -x["doubt"]); rand = [x for x in chosen if x["why"] == "random"]; rnd.shuffle(rand)
    order = []
    while hard or rand: order += hard[:2] + rand[:1]; hard, rand = hard[2:], rand[1:]  # doubtful first, with every third page drawn at random
    (HERE / "img").mkdir(exist_ok=True)
    with Pool(7) as pool: pool.map(picture, order)
    (HERE / "pages.json").write_text(json.dumps(order, indent=1))
    print(len(order), "pages from", len({x["rel"] for x in order}), "documents;", sum(x["test"] for x in order), "test pages")
    print(collections.Counter((x["why"], x["label"]) for x in order))
