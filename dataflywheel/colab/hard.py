"""The free code checks on real hard pages, with a frozen copy of plan_united's checks.   python hard.py WORK REPLIES.jsonl OUT.json
REPLIES may be the word "draft": then the code's own draft is checked."""
import collections, json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
WORK = Path(sys.argv[1]) if len(sys.argv) > 3 else Path("."); sys.path[:0] = [str(WORK / "src"), str(Path(__file__).resolve().parent)]
import re, unicodedata
import pymupdf
import task


def tokens(t): return [w.lower() for w in re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", t))]


def place(blocks, words):
    """A box for each table: the run of words on the page that fits it best (as in colab_ui/claude_fix.py)."""
    flat = [(t, w[:4]) for w in words for t in tokens(w[4])]
    for b in blocks:
        want = tokens(b.get("text") or " ".join(c for r in b.get("rows", []) for c in r if c not in ("<<", "^^"))); b["box"] = None
        if not want or not flat: continue
        n, need, best = len(want), collections.Counter(want), (0, 0)
        for i in range(max(1, len(flat) - n + 1)):
            hit = sum((collections.Counter(t for t, _ in flat[i:i + n]) & need).values())
            if hit > best[0]: best = (hit, i)
        if best[0] >= .6 * n: bx = [x for t, x in flat[best[1]:best[1] + n] if t in need]; b["box"] = [round(f(x[k] for x in bx), 1) for k, f in enumerate((min, min, max, max))]


def one(j):
    key, pdf, blocks = j
    if not blocks: return key, {"fail": ["no answer"], "lost": True}
    import checks, read_tables, table_notes
    from read_pymupdf import words_on
    from page_html import page_html
    blocks = [{"text": "", "size": 10, "bold": False, **b, "id": f"b{i}"} for i, b in enumerate(blocks, 1)]
    try:
        with pymupdf.open(pdf) as d:
            place(blocks, d[0].get_text("words")); words = words_on(d[0])[0]
            fit = [read_tables.judge([list(x) for x in b["rows"]], b["box"], words, d[0], False) for b in blocks if b["type"] == "table" and b["box"]]
        r = checks.check(pdf, page_html(blocks, "page", 1), blocks); fail = r["fail"] + table_notes.problems(pdf, blocks)["fail"]
        fail += [f"table: {(t['why'] or [t['verdict']])[0]}" for t in fit if t["verdict"] not in ("correct", "list")]
        fail += [f"an amount is read apart from its text: {a}"] if (a := read_tables.amounts_apart(blocks)) else []
        return key, {"fail": fail, "lost": "words missing" in r["fail"]}
    except Exception as e: return key, {"fail": [f"could not be checked: {type(e).__name__}: {e}"], "lost": False}


def main(work, replies):
    pages = {p["key"]: p for p in map(json.loads, open(work / "dev_hard.jsonl"))}
    got = {k: p["draft"] for k, p in pages.items()} if str(replies) == "draft" else {r["key"]: task.parse(r["text"]) for r in map(json.loads, open(replies)) if r["key"] in pages}
    with ProcessPoolExecutor(4) as pool: return dict(pool.map(one, [(k, str(work / "pdf" / f"{p['file']}.pdf"), got.get(k)) for k, p in pages.items()]))


if __name__ == "__main__":
    res = main(WORK, sys.argv[2]); Path(sys.argv[3]).write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(sum(not r["fail"] for r in res.values()), "of", len(res), "pass the code checks;", sum(r["lost"] for r in res.values()), "with words missing")
