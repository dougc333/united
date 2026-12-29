"""Make an easy page hard: spoil the stored words and the draft, leave the picture and the right answer alone. Uses no model.

The kinds follow the hard pages of batch 2 after its symbol pages are taken out (those need a list of symbols, not a model).
"""
import copy, random, re

KINDS = {"table": .58, "both": .12, "words": .08, "garbled": .14, "scan": .08}


def tables(blocks, rng, steps=(1, 2, 2, 3)):
    """One to three (round 2: three to five) of the mistakes that the code's tables have on hard pages."""
    blocks = copy.deepcopy(blocks); done = []
    for _ in range(rng.choice(steps)):
        i = rng.choice([i for i, b in enumerate(blocks) if b["type"] == "table"] or [-1])
        if i < 0: break
        t = blocks[i]; rows = t["rows"]; n, m = len(rows), len(rows[0]); join = lambda a, b: " ".join(x for x in (a, b) if x and x not in ("<<", "^^"))
        how = rng.choice(("merge columns", "split column", "shift column", "merge rows", "swap cells", "as text"))
        if how == "merge columns" and m > 2: j = rng.randrange(m - 1); t["rows"] = [r[:j] + [join(r[j], r[j + 1])] + r[j + 2:] for r in rows]
        elif how == "split column":
            j = rng.randrange(m); at = rng.uniform(.3, .7); new = []
            for r in rows: w = r[j].split() if r[j] not in ("<<", "^^") else []; k = round(len(w) * at); new.append(r[:j] + [" ".join(w[:k]), " ".join(w[k:])] + r[j + 1:])
            t["rows"] = new
        elif how == "shift column" and n > 3:
            j, a = rng.randrange(m), rng.randrange(1, n - 1); col = [r[j] for r in rows]; col = col[:a] + [""] + col[a:-1] if not col[-1] else col[:a] + col[a + 1:] + [col[a]]
            for r, c in zip(rows, col): r[j] = c
        elif how == "merge rows" and n > 2:
            a = rng.randrange(1, n - 1); t["rows"] = rows[:a] + [[join(x, y) for x, y in zip(rows[a], rows[a + 1])]] + rows[a + 2:]
        elif how == "swap cells" and n > 2:
            a = rng.randrange(1, n - 1); j = rng.randrange(m); rows[a][j], rows[a + 1][j] = rows[a + 1][j], rows[a][j]
        elif how == "as text" and rng.random() < .5:
            blocks[i:i + 1] = [{"type": "paragraph", "text": " ".join(c for c in r if c not in ("<<", "^^", ""))} for r in rows]
        else: continue
        done.append(how)
    return blocks, done


def change(blocks, f):
    """The same change in every text of the draft."""
    return [{**b, "rows": [[c if c in ("<<", "^^") else f(c) for c in r] for r in b["rows"]]} if b["type"] == "table" else {**b, "text": f(b.get("text") or "")} for b in blocks]


def spoil(key, stored, blocks, steps=(1, 2, 2, 3)):
    """(kind, stored words, draft) for one page. The same page is always spoiled the same way (in round 1 not for garbled letters: the words that were hit are only in rounds.zip)."""
    rng = random.Random("flywheel " + key); has = any(b["type"] == "table" for b in blocks)
    kinds = {k: v for k, v in KINDS.items() if has or k not in ("table", "both")}
    kind = rng.choices(list(kinds), kinds.values())[0]; draft = copy.deepcopy(blocks)
    if kind in ("table", "both"):
        for _ in range(20):
            draft, done = tables(blocks, rng, steps)
            if done: break
    if kind in ("words", "both"):
        words = stored.split(); gone = set()
        for _ in range(rng.randint(1, 3)):
            if len(words) > 20: a = rng.randrange(len(words) - 8); gone |= set(words[a:a + rng.randint(3, 8)])
        twice = rng.choice(words) if words else ""
        stored = "\n".join(" ".join(w for w in l.split() if w not in gone) for l in stored.split("\n"))
        draft = change(draft, lambda t: " ".join(w + " " + w if w == twice else w for w in t.split() if w not in gone))
    if kind == "garbled":  # a font without a letter table: each letter is some other sign, always the same one
        letters = [chr(c) for c in range(33, 127)]; to = [chr(0xE000 + c) for c in range(33, 127)] if rng.random() < .5 else ["\ufffd"] * 94
        table = str.maketrans(dict(zip(letters, to))); share = rng.choice((.3, .6, 1)); hit = {w for w in sorted(set(stored.split())) if rng.random() < share}
        f = lambda t: "\n".join(" ".join(w.translate(table) if w in hit else w for w in l.split()) for l in t.split("\n"))
        stored, draft = f(stored), change(draft, f)
    if kind == "scan": stored, draft = "", []
    return kind, stored, draft
