"""PDFs that may be in a language other than English and Spanish: every page is read. Writes other_languages.jsonl."""
import collections, json, unicodedata
from concurrent.futures import ProcessPoolExecutor
import languages as L
def script(path):
    import fitz
    c = collections.Counter()
    for pg in fitz.open(path):
        for ch in pg.get_text()[:3000]:
            if ch.isalpha(): c[unicodedata.name(ch, "?").split()[0]] += 1
    return dict(c.most_common(3))
def full(p):
    r = L.one(L.ROOT + p, True)
    return [*r, script(L.ROOT + p)]
if __name__ == "__main__":
    R = [json.loads(l) for l in open("languages.jsonl")]
    pick = [p for p, n, c in R if sum(v for k, v in c.items() if k not in ("en", "es", "unclear", "error")) > .3 * max(1, sum(c.values()))]
    with ProcessPoolExecutor(6) as ex, open("other_languages.jsonl", "w") as out:
        for r in ex.map(full, pick, chunksize=4): out.write(json.dumps(r) + "\n")
