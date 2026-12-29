"""Everyday words and typing errors that the author of the search didn't write, read once from Wikipedia (CC BY-SA 4.0) into public_words.json.

Redirect titles: what people type to reach an article, 'Heart doctor' to Cardiology, with their real misspellings. Every specialty name of the index is looked up; nothing is picked by hand.
'Lists of common misspellings': only the kinds of errors are kept, for example 'ie' for 'ei', and how often.   bin/py search_evals/public_words.py"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from difflib import SequenceMatcher

from provider_search.data import HOME, index_path, plain, read_only

API = "https://en.wikipedia.org/w/api.php?"
PERSON = re.compile(r"(ists?|icians?|doctors?|doc|specialists?|surgeons?|physicians?|dentists?|therapists?|psychotherapists?|counsell?ors?|midwife|midwives|chiropractors?|nurses?)$", re.I)


def get(**q) -> dict:
    url = API + urllib.parse.urlencode({"format": "json", "action": "query", **q})
    for attempt in range(6):
        time.sleep(2)
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "small-research-script/1.0"}), timeout=60))
        except urllib.error.HTTPError as e:                      # it says how long to wait
            if e.code != 429:
                raise
            time.sleep(min(120, int(e.headers.get("Retry-After") or 0) or 15 * (attempt + 1)))
    raise RuntimeError("Wikipedia asks to stop")


def redirects(names: list[str]) -> tuple[dict, dict]:
    """-> (name -> article it leads to, article -> redirect titles)"""
    to, titles = {}, defaultdict(set)
    for i in range(0, len(names), 20):
        part, more = names[i:i + 20], {}
        while True:
            r = get(titles="|".join(part), prop="redirects", rdlimit=500, redirects=1, maxlag=5, **more)
            step = {x["from"]: x["to"] for k in ("normalized", "redirects") for x in r["query"].get(k, [])}
            pages = {p["title"]: p for p in r["query"].get("pages", {}).values() if "missing" not in p}
            for n in part:
                t = n
                while t in step:
                    t = step[t]
                if t in pages:
                    to[n] = t
            for t, p in pages.items():
                titles[t] |= {x["title"] for x in p.get("redirects", [])} | {t}
            if "continue" not in r:
                break
            more = r["continue"]
    return to, titles


def errors() -> tuple[Counter, int, Counter]:
    """How people misspell: (right letters, wrong letters) with one letter before, and how many errors a word has."""
    r = get(prop="revisions", rvprop="content", rvslots="main", titles="Wikipedia:Lists of common misspellings/For machines")
    text = next(iter(r["query"]["pages"].values()))["revisions"][0]["slots"]["main"]["*"]
    pairs = [(m[0].lower(), m[1].lower()) for m in re.findall(r"^\s*([A-Za-z]+)->([A-Za-z]+)\s*$", text, re.M)]
    kinds, many = Counter(), Counter()
    for wrong, right in pairs:
        ops = [o for o in SequenceMatcher(None, right, wrong, autojunk=False).get_opcodes() if o[0] != "equal"]
        many[min(len(ops), 3)] += 1
        for _, a, b, c, d in ops:
            a, c = (a - 1, c - 1) if a and c and right[a - 1] == wrong[c - 1] else (a, c)
            if b - a <= 4 and d - c <= 4:
                kinds[right[a:b], wrong[c:d]] += 1
    return kinds, len(pairs), many


if __name__ == "__main__":
    con = read_only(index_path())
    names = [r[0] for r in con.execute("select specialty, count(*) n from specialties group by 1 having n >= 200 order by n desc") if len(r[0].split()) <= 5]
    to, titles = redirects(names)
    groups = defaultdict(list)
    for n, t in to.items():
        groups[t].append(n)
    words = {}
    for t, specialties in sorted(groups.items()):
        said = sorted({x for x in titles[t] if PERSON.search(x) and not re.search(r"[():]|list of|history", x, re.I)}, key=str.lower)
        if said:
            words[t] = {"specialties": sorted(specialties), "titles": said}
    kinds, n, many = errors()
    out = {"source": "English Wikipedia, redirect titles and 'Wikipedia:Lists of common misspellings/For machines', CC BY-SA 4.0", "read": time.strftime("%Y-%m-%d"),
           "looked_up": len(names), "found": len(to), "words": words, "misspelled_words": n, "errors_in_a_word": dict(many), "errors": [[a, b, c] for (a, b), c in kinds.most_common() if c > 1]}
    (HOME / "public_words.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(len(names), "specialty names,", len(to), "lead to an article;", len(words), "articles with", sum(len(w["titles"]) for w in words.values()), "words for a person;", n, "misspellings,", many, kinds.most_common(12))
