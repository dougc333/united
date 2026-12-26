"""Main language of every PDF, from up to 12 pages spread over it. Reads only. Writes languages.jsonl."""
import collections, glob, json, os, re, sys
from concurrent.futures import ProcessPoolExecutor
import fitz
ROOT = "/Users/dc/united/"
W = {"en": "the and of to for you your is with are this that not from will or".split(),
     "es": "de la que el los para su en con una por las del usted no se".split(),
     "pt": "de que não para seu sua com uma os você do da em ou são ao".split(),
     "fr": "de les des et vous pour votre est dans une avec ou pas le ki nan".split(),
     "ht": "nan pou yon ki ou yo ak nou pa se gen oswa sa fè plan".split(),
     "vi": "của và các cho không được là quý vị một trong có với để".split(),
     "tl": "ang ng sa mga na ay para kung o iyong ka hindi at inyong".split(),
     "so": "iyo ama waxaad ka ku ee oo waa kuu in aad si la wax".split(),
     "de": "der die und das sie ist für mit nicht oder ihre von".split(),
     "hmn": "koj los yog cov thiab rau kom tau ntawm qhov kev lub".split(),
     "pl_it": "i w na z do nie się jest di il che per non della".split()}
W = {k: set(v) for k, v in W.items()}
def page_language(t):
    letters = [c for c in t if c.isalpha()]
    if len(letters) < 60: return None
    odd = sum(ord(c) > 0x2FF and not 0x1E00 <= ord(c) <= 0x1EFF for c in letters) / len(letters)
    words = re.findall(r"[^\W\d_]+", t.lower())
    s = {k: sum(w in v for w in words) / max(1, len(words)) for k, v in W.items()}
    top = max(s, key=s.get)
    if odd > .3: return "other script"
    if s["en"] >= .12 and s["en"] >= .7 * s[top]: return "en"
    return top if s[top] >= .1 else "unclear"
def one(path, every=False):
    try:
        d = fitz.open(path); n = len(d)
        ps = range(n) if every or n <= 12 else sorted({round(i * (n - 1) / 11) for i in range(12)})
        c = collections.Counter(page_language(d[p].get_text()) for p in ps); c.pop(None, None)
        return path.replace(ROOT, ""), n, dict(c)
    except Exception as e:
        return path.replace(ROOT, ""), 0, {"error": 1}
if __name__ == "__main__":
    fs = sorted(os.path.join(a, f) for a, _, b in os.walk(ROOT + "pdfs") for f in b if f.lower().endswith(".pdf"))
    with ProcessPoolExecutor(6) as ex, open("languages.jsonl", "w") as out:
        for r in ex.map(one, fs, chunksize=8): out.write(json.dumps(r) + "\n")
