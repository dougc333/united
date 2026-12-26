"""Which documents are drug lists, and how do their pages look? Samples every non-directory document; writes out/survey.jsonl."""
import json, re, sqlite3, sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
import pymupdf
ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
pymupdf.TOOLS.mupdf_display_errors(False)
ES = set("de la los las para con medicamento medicamentos nivel que del por una su".split())
EN = set("the of and for with drug drugs tier your you is are may to".split())
STR = re.compile(r"\b\d[\d.,\-/]*\s?(?:mg|mcg|ml|gm|unit|%|meq)", re.I)

def look(rel):
    try: d = pymupdf.open(ROOT / rel)
    except Exception as e: return {"path": rel, "error": str(e)[:100]}
    n = len(d); k = sorted({0, *(round(n * f) for f in (.15, .3, .45, .6, .75, .9))} & set(range(n)))
    out = []; words = Counter()
    for i in k:
        p = d[i]; t = p.get_text(); w = re.findall(r"[a-záéíóúñ]+", t.lower()); words.update(w)
        out.append({"p": i + 1, "w": len(w), "size": [round(p.rect.width), round(p.rect.height)], "strengths": len(STR.findall(t)),
                    "head": " | ".join(x.strip() for x in t.split("\n")[:14] if x.strip())[:260]})
    return {"path": rel, "pages": n, "es": sum(words[x] for x in ES), "en": sum(words[x] for x in EN), "sample": out}

if __name__ == "__main__":
    c = sqlite3.connect(f"file:{ROOT}/rsi/data/corpus.db?mode=ro", uri=True)
    q = "select rel_path from documents where (is_canonical_doc=1 or rel_path glob '*Medical_PDL*') and rel_path not in (select rel_path from canonical_pages where route_category='provider_directory')"
    rels = [r for r, in c.execute(q) if (ROOT / r).exists()]
    print(len(rels), flush=True)
    with Pool(3) as pool, open(HERE / "out/survey.jsonl", "w") as f:
        for r in pool.imap_unordered(look, rels, 8): f.write(json.dumps(r) + "\n")
