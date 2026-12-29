"""Do two readers put the same text in the same row and column? Compares a table of the answer with Docling's table. No model.
A merged cell counts at every place it covers, and rows and columns that are empty don't count. When one reader has an extra empty or merged-away row or column, the
others keep their order and are lined up first. A watermark such as SAMPLE in a cell of its own counts as empty. Letters and digits only; their order inside a cell doesn't matter, because Docling mixes it up at times.
    /Users/dc/geha/.venv/bin/python position.py      the dev and test answers of both rounds: counts only for test; writes position.json"""
import collections as C, json, re, sys
from functools import lru_cache
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / "corpus/home/src")); sys.dont_write_bytecode = True
LEFT, UP = "<<", "^^"


@lru_cache(None)
def bag(c): return C.Counter() if c.strip() in ("SAMPLE", "DRAFT", "SPECIMEN") else C.Counter(re.sub(r"[\W_]+", "", c).casefold())  # a watermark is no text


def like(a, b):
    x, y = bag(a), bag(b); n = max(x.total(), y.total())
    return n == 0 or (x & y).total() >= .95 * n


def full(rows):
    """Every place holds the text of the cell that covers it; then empty rows and columns go. Second result: is this place the cell's own corner?"""
    g = [list(r) + [""] * (max(map(len, rows)) - len(r)) for r in rows]; own = [[c not in (LEFT, UP) and bool(bag(c)) for c in r] for r in g]
    for i, r in enumerate(g):
        for j, c in enumerate(r):
            if c == LEFT: r[j] = r[j - 1] if j else ""
            elif c == UP: r[j] = g[i - 1][j] if i else ""
    I = [i for i in range(len(g)) if any(own[i])]; J = [j for j in range(len(g[0])) if any(own[i][j] for i in I)]
    return [[g[i][j] for j in J] for i in I], [[own[i][j] for j in J] for i in I]


def line_up(a, b):
    """Longest common order of two lists of rows (or columns), by how much they have in common. Pairs of indexes."""
    n, m = len(a), len(b); s = [[0] * (m + 1) for _ in range(n + 1)]
    f = [[sum((x & y).values()) / max(1, max(sum(x.values()), sum(y.values()))) for y in b] for x in a]
    for i in range(n):
        for j in range(m): s[i + 1][j + 1] = max(s[i][j + 1], s[i + 1][j], s[i][j] + f[i][j])
    out, i, j = [], n, m
    while i and j:
        if s[i][j] == s[i - 1][j]: i -= 1
        elif s[i][j] == s[i][j - 1]: j -= 1
        else: out.append((i - 1, j - 1)); i -= 1; j -= 1
    return out[::-1]


def misplaced(a, b):
    """Cells of either table whose text is not at the same place in the other one, and all cells."""
    (a, oa), (b, ob) = full(a), full(b)
    if not a or not b: return 1, 1
    key = lambda c: "".join(sorted(re.sub(r"[\W_]+", "", c).casefold()))
    if (len(a), len(a[0])) == (len(b), len(b[0])): R, K = [(i, i) for i in range(len(a))], [(j, j) for j in range(len(a[0]))]
    else: R = line_up([C.Counter(map(key, r)) for r in a], [C.Counter(map(key, r)) for r in b]); K = line_up([C.Counter(map(key, c)) for c in zip(*a)], [C.Counter(map(key, c)) for c in zip(*b)])
    bad = n = 0
    for x, ox, y, r, k in ((a, oa, b, dict(R), dict(K)), (b, ob, a, {q: p for p, q in R}, {q: p for p, q in K})):
        for i, row in enumerate(x):
            for j, c in enumerate(row):
                if ox[i][j]: n += 1; bad += not (i in r and j in k and like(c, y[r[i]][k[j]]))
    return bad, n


def page(blocks, docling):
    """[(misplaced cells, all cells)] for each table of the answer against the Docling table that fits best."""
    return [min((misplaced(t["rows"], d) for d in docling), key=lambda q: q[0] / q[1], default=(1, 1)) for t in blocks if t["type"] == "table"]


def holds(blocks, rel, n):
    import read_tables
    return all(b == 0 for b, _ in page(blocks, read_tables.earlier_docling(rel, n) or []))


if __name__ == "__main__":
    import read_tables
    e2, e1 = (json.loads((HERE / f).read_text()) for f in ("exp2.json", "exp1.json")); out = {}
    for name, v in ("dev", e2["dev_exact"]), ("test", e2["test_exact"]), ("round 1 dev", e1["dev_exact"]), ("checked 20", None):
        if v is None: import random; v = random.Random(20).sample(e1["train_tables"], 20)
        r = {}
        for d, p, rel, _ in v: r[f"{d}/page-{p:03d}"] = page(json.loads(Path(f"/Users/dc/plan_united/out_batch2/{d}/page-{p:03d}/blocks.json").read_text()), read_tables.earlier_docling(rel, p) or [])
        fail = [k for k, q in r.items() if any(b for b, _ in q)]; share = [sum(b for b, _ in r[k]) / sum(n for _, n in r[k]) for k in fail]
        print(f"{name}: {len(fail)} of {len(r)} pages have a cell at another place; misplaced share of their cells: up to 5% on {sum(s <= .05 for s in share)}, up to 20% on {sum(.05 < s <= .2 for s in share)}, more on {sum(s > .2 for s in share)}"); out[name] = fail
    (HERE / "position.json").write_text(json.dumps(out))
