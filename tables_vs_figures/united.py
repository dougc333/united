"""Label every United document from its pages (up to 10 spread through it, no provider directories).   python united.py
Writes united_pages.jsonl; picks up where it stopped. Read only. Reads all languages: the rules don't look at the words."""
import collections, json, sqlite3, time
from multiprocessing import Pool
import pymupdf
from pick import HERE, UNITED
from rules import look
OUT = HERE / "united_pages.jsonl"
def scan(job):
    rel, pages = job; pymupdf.TOOLS.mupdf_display_errors(False); out = []
    try:
        with pymupdf.open(UNITED / rel) as d:
            for p in pages:
                r = look(d[p - 1]); out.append(dict(rel=rel, page=p, label=r["label"], doubt=r["doubt"], words=r["words"], pics=r["pics"], table_share=r["table_share"], why=[(x["kind"], x["why"]) for x in r["regions"]][:5]))
    except Exception as e: out.append(dict(rel=rel, page=0, label="error", why=repr(e)[:100]))
    return out
if __name__ == "__main__":
    db = sqlite3.connect("file:/Users/dc/united/rsi/data/corpus.db?mode=ro", uri=True); docs = collections.defaultdict(list)
    for r, p in db.execute("select rel_path,page_num from canonical_pages c join documents d using(doc_id,rel_path) where is_canonical_doc=1 and d.error is null and route_category<>'provider_directory' order by 1,2"): docs[r].append(p)
    done = {json.loads(l)["rel"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()
    jobs = [(r, p if len(p) <= 10 else [p[round(i * (len(p) - 1) / 9)] for i in range(10)]) for r, p in docs.items() if r not in done and (UNITED / r).exists()]
    print(len(jobs), "documents", sum(len(p) for _, p in jobs), "pages", flush=True); t = time.time()
    with Pool(7) as pool, OUT.open("a") as f:
        for n, rows in enumerate(pool.imap_unordered(scan, jobs, chunksize=4), 1):
            f.writelines(json.dumps(x) + "\n" for x in rows)
            if n % 500 == 0: f.flush(); print(n, round(time.time() - t), "s", flush=True)
