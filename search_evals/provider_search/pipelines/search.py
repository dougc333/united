"""BM25 search over the entries. All its settings are in `Settings`; search_config.json holds the ones the agent uses."""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import asdict, dataclass, fields
from functools import lru_cache

from provider_search.data import HOME, digits, phones_in, plain
from provider_search.pipelines.everyday import translate
from provider_search.pipelines.index_text import STATES, belongs_to, variant_connection

CONFIG = HOME / "search_config.json"           # the settings the agent uses; only loop.py changes it


@dataclass(frozen=True)
class Settings:
    """Every setting of the search. The defaults are plain BM25. A new idea gets a setting here, with a default that changes nothing."""
    drop_filler: bool = False                # leave out words like "find", "the", "provider"
    drop_phrases: bool = False               # leave out "accepting new patients" and "who can I call"
    near_spellings: int = 0                  # for a rare or unknown word, also try up to this many known words one letter away
    every_word_first: bool = False           # entries with every word first, then without the most common ones. Off: any word is enough
    numbers_decide: bool = False             # an NPI or phone number in the question decides alone
    weights: tuple[float, ...] = (1.0, 1.0, 1.0, 1.0, 1.0)      # name, specialty, place, numbers, other
    everyday_list: bool = False              # the fixed list for words like "heart doctor"
    fix_unknown: int = 0                     # only for a word that no entry has: also try up to this many known words one letter away
    state_names: bool = False                # "Texas" also searches for TX
    index_text: str = "printed"              # what is written into the search table: see index_text.py

    @staticmethod
    def of(values: dict) -> Settings:
        s = Settings(**{**values, "weights": tuple(float(w) for w in values.get("weights", Settings.weights))})
        if any(type(getattr(s, f.name)) is not type(f.default) for f in fields(s)) or len(s.weights) != 5:
            raise ValueError(f"wrong kind of value in {values}")
        return s

    def dict(self) -> dict:
        return {**asdict(self), "weights": list(self.weights)}


@lru_cache(maxsize=1)
def current() -> Settings:
    return Settings.of(json.loads(CONFIG.read_text())["settings"])


FILLER = set("a an and any are at by can do does for find from give has have how i in is it list me much my near number of on or phone please provider providers"
             " show tell that the their there they to want what whats when where which who whose with work works address addresses npi npis office offices dr doctor all are different listed looking many name names need related".split())
ACCEPTING = re.compile(r"\b(that |who )?(are )?(accept|accepts|accepting|taking) new patients\b", re.I)      # a filter's job; "new" alone may be New York

CALLING = re.compile(r"\bwho (can|could|should) (i|we) (call|see|visit|contact)\b", re.I)                # as a phrase, because Call is also a surname


def content_words(query: str, s: Settings) -> list[str]:
    """The words to search for. With numbers_decide, phone numbers become one word, as in the index."""
    if s.drop_phrases:
        query = CALLING.sub(" ", ACCEPTING.sub(" ", query))
    if s.numbers_decide:
        query = re.sub(r"(?<!\d)\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)", lambda m: f" {digits(m.group())} ", query)
    states = {s.lower() for s in re.findall(r",\s*([A-Z]{2})\b", query)}               # "Gary, IN" is Indiana, not a filler word
    words = list(dict.fromkeys(plain(query).split()))
    return s.drop_filler and [w for w in words if w not in FILLER or w in states] or words


def fetch(con: sqlite3.Connection, match: str, k: int, weights: tuple[float, ...]) -> list[tuple[int, float]]:
    # bm25() in SQLite is better when it is smaller. Ties go to the lower id, as in assignment1-harness.
    return [(r[0], -r[1]) for r in con.execute(f"select rowid, bm25(entries, {', '.join(map(str, weights))}) score from entries where entries match ? order by score, rowid limit ?", (match, k))]


def count(con: sqlite3.Connection, word: str) -> int:
    r = con.execute("select doc from words where term=?", (word,)).fetchone()
    return r[0] if r else 0


def one_edit(word: str) -> set[str]:
    """All words one missing, extra, changed or swapped letter away."""
    letters, cuts = "abcdefghijklmnopqrstuvwxyz", [(word[:i], word[i:]) for i in range(len(word) + 1)]
    return ({a + b[1:] for a, b in cuts if b} | {a + b[1] + b[0] + b[2:] for a, b in cuts if len(b) > 1}
            | {a + c + b[1:] for a, b in cuts if b for c in letters} | {a + c + b for a, b in cuts for c in letters}) - {word}


@lru_cache(maxsize=10_000)
def spellings(con: sqlite3.Connection, word: str, limit: int) -> tuple[str, ...]:
    """The word, and for a word that is rare or unknown also up to `limit` known words one letter away. Numbers are never changed."""
    if not limit or len(word) < 4 or not word.isalpha() or count(con, word) > 20:
        return (word,)
    near = sorted(one_edit(word))
    known = con.execute(f"select term, doc from words where term in ({','.join('?' * len(near))}) order by doc desc limit ?", (*near, limit)).fetchall()
    return (word, *(r[0] for r in known))


def state_codes(query: str) -> list[str]:
    """'Charleston West Virginia' -> ['wv'], not also Virginia."""
    text, found = f" {plain(query)} ", []
    for code, name in sorted(STATES.items(), key=lambda x: -len(x[1])):
        if f" {plain(name)} " in text:
            found.append(code.lower())
            text = text.replace(f" {plain(name)} ", " | ")
    return found


def search(con: sqlite3.Connection, query: str, k: int = 10, settings: Settings | None = None) -> list[tuple[int, float]]:
    """-> (record id, score), best first."""
    s = settings or current()
    weights = s.weights
    if s.index_text != "printed" and belongs_to(con):              # a small test index has no variants
        con, weights = variant_connection(s.index_text), (*s.weights, s.weights[1])      # the extra words count as much as the specialty
    query, specialties = translate(query) if s.everyday_list else (query, [])
    words = content_words(query, s)
    numbers = [w for w in words if s.numbers_decide and w.isdigit() and len(w) >= 9]
    if numbers:                              # an NPI, phone number or provider id decides alone: nothing similar is offered
        return fetch(con, " OR ".join(f'"{n}"' for n in numbers), k, weights)
    if s.state_names:
        words = list(dict.fromkeys([*words, *state_codes(query)]))
    near = {w: spellings(con, w, s.near_spellings or (s.fix_unknown if not count(con, w) else 0)) for w in words}
    groups = [(sum(count(con, x) for x in near[w]), "(" + " OR ".join(f'"{x}"' for x in near[w]) + ")") for w in words]
    groups = [g for n, g in sorted(groups) if n]                    # rarest first, unknown words out
    if specialties:                          # asked for by the user, so it is the last to be given up
        groups.insert(0, "specialty : (" + " OR ".join(f'"{x}"' for x in specialties) + ")")
    if not s.every_word_first:
        return fetch(con, " OR ".join(groups), k, weights) if groups else []
    found: dict[int, float] = {}
    for size in range(len(groups), 0, -1):
        if size < len(groups) and size < (len(groups) + 1) // 2:    # fewer than half of the words is not a match
            break
        for i, score in fetch(con, " AND ".join(groups[:size]), k + len(found), weights):
            found.setdefault(i, score)
        if len(found) >= k:
            break
    return list(found.items())[:k]


__all__ = ["Settings", "current", "search", "phones_in"]
