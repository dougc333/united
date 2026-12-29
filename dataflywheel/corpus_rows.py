"""Docling's table rows of every page in corpus/pool.jsonl, as short hashes without numbers. No model.   -> corpus/rows.jsonl  (used to skip pages that repeat others before the slow reading)"""
import hashlib, json, re, sys
from multiprocessing import Pool
from pathlib import Path
import lxml.html
HERE = Path(__file__).resolve().parent; MD = HERE.parent / "table-extraction/colab-md"
def one(x):
    try: t = lxml.html.parse(str(MD / Path(x["rel"]).with_suffix("") / f"page-{x['page']:03d}.html")).getroot()
    except Exception: return x["rel"], x["page"], []
    r = [re.sub(r"[\W\d_]+", "", " ".join(tr.itertext())).lower() for tr in t.iter("tr")]
    return x["rel"], x["page"], [hashlib.md5(q.encode()).hexdigest()[:12] for q in r if len(q) >= 6]
if __name__ == "__main__":
    pool = [json.loads(l) for l in open(HERE / "corpus/pool.jsonl")]
    with Pool(5) as p: got = p.map(one, pool, 50)
    (HERE / "corpus/rows.jsonl").write_text("".join(json.dumps(g) + "\n" for g in got)); print(len(got), "pages,", len({q for *_, r in got for q in r}), "different rows of", sum(len(r) for *_, r in got))
