"""Pages like the ones marked to be left out, found by code: language-help notices, legal notices, covers and blank pages. Reads only; writes leave_out_like.jsonl.
Provider directories are not looked at."""
import json, re, sys, unicodedata
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, "../src")
import pymupdf
from config import PDFS
import pick
pymupdf.TOOLS.mupdf_display_errors(False)
SCRIPTS = "LATIN CJK HANGUL HIRAGANA KATAKANA ARABIC CYRILLIC THAI KHMER LAO ETHIOPIC DEVANAGARI GUJARATI BENGALI ARMENIAN GREEK HEBREW MYANMAR GURMUKHI TAMIL TELUGU MALAYALAM CHEROKEE".split()
NAMES = "english spanish español cantonese mandarin chinese chuukese french français german deutsch hawaiian ilocano japanese korean marshallese samoan tagalog tongan vietnamese visayan russian arabic portuguese português italian polish polski creole kreyòl hindi hmong khmer cambodian lao laotian somali navajo farsi persian urdu gujarati bengali punjabi amharic cushite oromo ukrainian romanian serbo-croatian thai armenian burmese nepali swahili yiddish greek albanian bantu karen turkish".split()
def kind(t):
    low = t.lower(); words = len(t.split()); sc = {}
    for ch in t:
        if ch.isalpha() and not ch.isascii():
            s = unicodedata.name(ch, "?").split()[0]
            if s in SCRIPTS and s != "LATIN": sc[s] = sc.get(s, 0) + 1
    scripts = sum(n >= 8 for n in sc.values()); names = sum(bool(re.search(rf"\b{n}\b", low)) for n in NAMES)
    calls = len(re.findall(r"\bTTY\b|\b711\b|1-8\d\d-", t))
    if (scripts >= 4 or names >= 8 or (scripts >= 2 and names >= 4)) and calls >= 3: return "language help"
    if scripts >= 4: return "language help"
    if re.search(r"office for civil rights|oficina de derechos civiles", low) and re.search(r"discriminat|discrimin", low): return "nondiscrimination notice"
    if re.search(r"(page|p[aá]gina)\s+(is\s+|has been\s+)?(intentionally|intencionalmente|se dej)", low) and words < 40: return "blank"
    if words == 0: return "no text"
    if words < 25: return "under 25 words"
    return None
def doc(a):
    rel, g = a; p = PDFS.parent / rel; out = []
    if not p.exists(): return out
    try:
        with pymupdf.open(p) as d:
            for i, pg in enumerate(d, 1):
                t = pg.get_text(); k = kind(t)
                if k: out.append(dict(rel_path=rel, page=i, of=len(d), group=g, kind=k, words=len(t.split()), images=len(pg.get_images()), start=" ".join(t.split())[:150]))
    except Exception as e: out.append(dict(rel_path=rel, page=0, group=g, kind="error", start=str(e)[:80]))
    return out
if __name__ == "__main__":
    G = [(r, g) for r, (g, n) in pick.groups().items() if "direct" not in str(g)]
    import collections; print(len(G), collections.Counter(g for _, g in G), flush=True)
    c = collections.Counter()
    with ProcessPoolExecutor(3) as ex, open("leave_out_like.jsonl", "w") as f:
        for r in ex.map(doc, G, chunksize=8):
            for x in r: c[x["group"], x["kind"]] += 1; f.write(json.dumps(x, ensure_ascii=False) + "\n")
    print(*sorted(c.items(), key=str), sep="\n")
