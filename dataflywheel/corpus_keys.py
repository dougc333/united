"""For every page of the documents in corpus/list.jsonl: a key of its words without numbers (as in families.py), and whether it is English. No model.   -> corpus/keys.jsonl"""
import hashlib, json, re
from multiprocessing import Pool
from pathlib import Path
import pymupdf
pymupdf.TOOLS.mupdf_display_errors(False)
HERE, UNITED = Path(__file__).resolve().parent, Path("/Users/dc/united")
EN, ES = set("the and of for to with your you is are or in on by may drug drugs use name not covered limit".split()), set("el la los las de del para con su que por una es o en y medicamento medicamentos cobertura límite nombre".split())


def one(job):
    rel, a, b = job; out = []
    try:
        with pymupdf.open(UNITED / rel) as d:
            for n in range(a, min(b, len(d))):
                ws = d[n].get_text().split(); w = sorted(x.lower() for x in ws if not re.search(r"\d", x)); s = [x.strip(".,:;()").lower() for x in ws]; en, es = sum(x in EN for x in s), sum(x in ES for x in s)
                out.append([n + 1, hashlib.md5(" ".join(w).encode()).hexdigest()[:16] if len(w) >= 25 else "", len(ws), en, es])
    except Exception as e: return rel, [], repr(e)[:100]
    return rel, out, ""


if __name__ == "__main__":
    jobs = []
    for l in open(HERE / "corpus/list.jsonl"):
        r = json.loads(l)["rel"]
        with pymupdf.open(UNITED / r) as d: n = len(d)
        jobs += [(r, a, a + 100) for a in range(0, n, 100)]
    got, bad = {}, []
    with Pool(8) as pool:
        for r, v, e in pool.imap_unordered(one, jobs, 2):
            got.setdefault(r, []).extend(v)
            if e: bad.append((r, e))
    (HERE / "corpus/keys.jsonl").write_text("".join(json.dumps({"rel": r, "pages": sorted(v)}) + "\n" for r, v in sorted(got.items())))
    print(len(got), "documents,", sum(map(len, got.values())), "pages; errors", bad[:5], len(bad))
