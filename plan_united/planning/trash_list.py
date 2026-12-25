"""Which PDFs are wholly in a language other than English and Spanish? Reads every page. Writes trash_list.tsv and kept_other.tsv. Moves nothing."""
import collections, json, os, re, unicodedata
from concurrent.futures import ProcessPoolExecutor
import languages as L
EN = set("the and of for you your with are this that not from will if we our can have get".split())
ES = set("para los las que con una por usted del su sus como más puede esta este ser si está".split())
SCRIPT = {"CYRILLIC": "Russian or Ukrainian", "CJK": "Chinese", "HANGUL": "Korean", "ARABIC": "Arabic or Persian", "MYANMAR": "Burmese", "DEVANAGARI": "Nepali or Hindi"}
WORDS = {"vi": "Vietnamese", "pt": "Portuguese", "ht": "Haitian Creole", "so": "Somali", "tl": "Tagalog", "fr": "French", "hmn": "Hmong", "de": "German"}
CODES = {"CHI": "Chinese", "CH": "Chinese", "VT": "Vietnamese", "VI": "Vietnamese", "KO": "Korean", "AR": "Arabic or Persian", "RU": "Russian or Ukrainian", "RUS": "Russian or Ukrainian", "UKR": "Russian or Ukrainian", "BUR": "Burmese", "PO": "Portuguese", "PT": "Portuguese", "POR": "Portuguese", "CRE": "Haitian Creole", "CR": "Haitian Creole", "HAI": "Haitian Creole", "HT": "Haitian Creole", "HAT": "Haitian Creole", "NEP": "Nepali or Hindi", "HIN": "Nepali or Hindi", "SO": "Somali", "TAG": "Tagalog"}
def look(p):
    import fitz
    d = fitz.open(L.ROOT + p); sc = collections.Counter(); ln = collections.Counter(); most = 0; pages = []
    for i, pg in enumerate(d):
        t = pg.get_text(); ws = re.findall(r"[^\W\d_]+", t.lower())
        for ch in t:
            if ch.isalpha() and ord(ch) > 0x2FF and not 0x1E00 <= ord(ch) <= 0x1EFF: sc[unicodedata.name(ch, "?").split()[0]] += 1
        k = L.page_language(t); ln[k] += 1
        e, s = sum(w in EN for w in ws), sum(w in ES for w in ws)
        if k == "pt": s = 0  # Portuguese shares these words
        if max(e, s) >= 25 and not (k in WORDS and e < 25 and s < 60): pages.append(i + 1)
    name = re.sub(r"\.pdf$", "", p.split("/")[-1], flags=re.I)
    code = next((CODES[c] for c in reversed(re.split(r"[-_ .]", name)) if c in CODES), None)
    main = [k for k, _ in ln.most_common() if k not in (None, "unclear")]
    by_text = SCRIPT.get(sc.most_common(1)[0][0]) if main and main[0] == "other script" and sc else WORDS.get(main[0]) if main else None
    return p, len(d), code, by_text, pages, dict((str(a), b) for a, b in ln.items())
if __name__ == "__main__":
    c = {json.loads(l)[0] for l in open("other_languages.jsonl")}
    c |= {p for p, _, _ in map(json.loads, open("languages.jsonl")) if set(re.split(r"[-_ .]", p.split("/")[-1])) & set(CODES)}
    with ProcessPoolExecutor(5) as ex: R = list(ex.map(look, sorted(c), chunksize=4))
    go, keep = [], []
    for p, n, code, text, pages, ln in R:
        why = "part English or Spanish, pages " + ",".join(map(str, pages[:8])) if pages else "language not certain" if not text or not code or code != text else ""
        (keep if why else go).append((p, n, code, text, why, ln))
    open("trash_list.tsv", "w").write("".join(f"{x[3]}\t{x[1]}\t{x[0]}\n" for x in go))
    open("kept_other.tsv", "w").write("".join(f"{x[3] or x[2]}\t{x[1]}\t{x[4]}\t{x[0]}\n" for x in keep))
    print("go", len(go), collections.Counter(x[3] for x in go), "pages", sum(x[1] for x in go))
    print("keep", len(keep), collections.Counter((x[4][:18], x[3] or x[2]) for x in keep).most_common(40))
    print("one page only is partly English:", sum(x[4].count(",") == 1 for x in keep))
    for x in keep:
        if x[4].startswith("lang") and (x[2] or x[3]): print("?", x[2], x[3], x[5], x[0].split("/")[-1])
