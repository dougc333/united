"""Language and type of the hard pages in planning/same_pages.csv. No AI. Writes planning/hard_pages.csv and prints counts."""
import csv
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf

from config import HOME, PDFS
from provider_pages import kind as provider_kind

EN = set("the and of to for you your in is are or with not may this that by on if be as from will have can at we our any all plan care".split())
ES = set("el la los las de del que y en para por su sus con una un es son se no si o al como puede usted este esta cuidado plan atención más".split()) - {"plan", "no"}
OTHER = {w: l for l, ws in {"fr/ht": "vous votre avec pour nou pou yo ak oswa sèvis", "vi": "quý vị của và hoặc được không dịch", "pt": "você não uma seu ou são", "tl": "ang mga ng sa iyong kung", "pl": "lub jest nie się dla"}.items() for w in ws.split()} 


DIRECTORY = re.compile(r"director(?:y|io)|provider-?list|providers?-(?:list|who)|terminated|termed|list-of-.*pharmac|findapharmacy", re.I)


def of_text(text):
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 40:
        return "unclear"
    strange = sum(ord(c) > 0x24F and not 0x1E00 <= ord(c) <= 0x1EFF and not 0xFB00 <= ord(c) <= 0xFB06 for c in letters) / len(letters)
    words = re.findall(r"[^\W\d_]+", text.casefold())
    n = max(1, len(words))
    en, es = sum(w in EN for w in words) / n, sum(w in ES for w in words) / n
    other = Counter(OTHER[w] for w in words if w in OTHER)
    if strange > 0.5:
        return "other"
    if strange > 0.15 and max(en, es) > 0.08:
        return "mixed"
    if en > 0.1 and es > 0.1 and min(en, es) > 0.4 * max(en, es):
        return "mixed"
    if max(en, es) >= 0.08:
        return "English" if en > es else "Spanish"
    if other and other.most_common(1)[0][1] / n > 0.1:
        return "other"
    return "unclear"


def by_name(rel):
    s = Path(rel).stem
    if re.search(r"(?:^|[-_ .])(?:es|sp|spa|spanish|espanol|español)(?:[-_ .(]|$)|/es/", s, re.I) or "/es/" in rel:
        return "Spanish"
    m = re.search(r"(?:^|[-_ ])(?:zh|ch|vi|ko|ru|ar|ht|hc|tl|il|my|ne|so|fr|pt|hmn|km|chinese|vietnamese|korean|russian|arabic|somali|burmese|nepali|haitian|bur|ukran|ukr|cre|rus|nep|vie|chi|kor|ilocano|tagalog|navajo)(?:[-_ (]|$)", s, re.I)
    return "other?" if m else "English?"


def document(job):
    rel, pages = job
    out = []
    with pymupdf.open(PDFS.parent / rel) as d:
        near = Counter(of_text(d[k].get_text()) for k in range(0, len(d), max(1, len(d) // 15)))
        near.pop("unclear", None)
        whole = near.most_common(1)[0][0] if near else None
        for p in pages:
            own = of_text(d[p - 1].get_text())
            out.append((rel, p, own, whole))
    return out


def twin(rel, names):
    """The English version of a Spanish document, if it is in the set."""
    tries = [rel.replace("/es/", "/en/")]
    base = [re.sub(r"(?i)([-_ .(]|^)(?:es|sp|spanish)(?=[-_ .)]|$)", lambda m: m[1] + e, t.rsplit("/", 1)[-1][:-4]) for t in tries for e in ("en", "")]
    flat = lambda s: re.sub(r"[\W_]+", "", s).casefold()  # noqa: E731
    return next((names[flat(b)] for b in base if flat(b) in names and names[flat(b)] != rel), None)


if __name__ == "__main__":
    rows = list(csv.DictReader(open(HOME / "planning/same_pages.csv", encoding="utf-8-sig")))
    why = {(r, p): w or "" for r, p, w in sqlite3.connect(f"file:{HOME / 'out_batch2/run.db'}?mode=ro", uri=True).execute("select rel_path,page,why from pages")}
    todo = defaultdict(list)
    for r in rows:
        todo[r["rel_path"]].append(int(r["page"]))
    seen = {}
    with ProcessPoolExecutor(6) as pool:
        for found in pool.map(document, todo.items(), chunksize=4):
            seen.update({(r, p): (own, whole) for r, p, own, whole in found})
    flat = lambda s: re.sub(r"[\W_]+", "", s).casefold()  # noqa: E731
    names = {}
    for f in PDFS.rglob("*.pdf"):
        names.setdefault(flat(f.stem), str(f.relative_to(PDFS.parent)))
    f = HOME / "planning/batch2_languages.csv"
    doc_lang = {r["rel_path"]: r["language"] for r in csv.DictReader(open(f, encoding="utf-8-sig"))} if f.exists() else {}
    out = []
    for r in rows:
        k = (r["rel_path"], int(r["page"]))
        own, whole = seen[k]
        w = why[k]
        garbled = bool(re.search(r"garbled|two scripts|scan|no text", w))
        lang, how = own, "page"
        if own == "unclear" or garbled and own not in ("English", "Spanish"):
            lang, how = (whole, "document") if whole in ("English", "Spanish") else ({"English?": "unclear", "other?": "other"}.get(by_name(k[0]), by_name(k[0])), "name")
        if DIRECTORY.search(k[0]) and lang in ("Spanish", "unclear") and by_name(k[0]) == "English?":
            lang, how = "English", "address list"  # names of streets and people look Spanish
        kind = "picture or scan" if "scan" in w or "no text" in w else "garbled text" if garbled else "table" if "table" in w else "amount apart from its text" if "amount" in w else "plain"
        go = lang in ("English", "mixed", "unclear") and doc_lang.get(k[0], "English") in ("English", "mixed", "unclear") and not DIRECTORY.search(k[0]) and not provider_kind(*k)  # the person, 2026-12-25: only English; address lists wait for their own batch
        out.append({"rel_path": k[0], "page": k[1], "copy": r["kind"], "language": lang, "told_by": how, "type": kind, "english_version": (twin(k[0], names) or "") if lang == "Spanish" else "", "directory": "yes" if DIRECTORY.search(k[0]) or provider_kind(*k) else "", "go": "yes" if go else "", "why": w[:120]})
    with open(HOME / "planning/hard_pages.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, out[0])
        w.writeheader()
        w.writerows(out)
    for name, part in (("all", out), ("exact copies once", [o for o in out if o["copy"] != "same"]), ("near copies once too", [o for o in out if o["copy"] == "different"])):
        print(name, len(part), dict(Counter(o["language"] for o in part)), "| Spanish with an English version:", sum(bool(o["english_version"]) for o in part))
    c = Counter((o["type"], o["language"]) for o in out)
    for t in dict.fromkeys(k[0] for k in c):
        print(t, {l: n for (a, l), n in c.items() if a == t})
