"""Read the pages of corpus/pool.jsonl with code, exactly as batch 2 was read (plan_united/src, frozen in corpus/home). No model.   -> corpus/read.jsonl
Takes the first page of every family, then the second, and so on, so stopping early leaves the families even. Pages of which more than half of Docling's
rows (corpus_rows.py) stand on a page before them are read last: drug lists repeat each other. Carries on where it stopped.
    /Users/dc/geha/.venv/bin/python corpus_read.py WORKERS CAP [HOW MANY]     CAP: most pages read from one family"""
import collections as C, json, os, random, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE / "corpus/home/src"), str(HERE / "colab")]; sys.dont_write_bytecode = True
import pymupdf
import read_pymupdf, run_tables, task
pymupdf.TOOLS.mupdf_display_errors(False)
UNITED = HERE.parent; TMP = Path(tempfile.gettempdir())


def group(jobs):
    out = []
    for x in jobs:
        f, t0 = TMP / f"corpus_{os.getpid()}.pdf", time.time()
        try:
            with pymupdf.open(UNITED / x["rel"]) as one:
                one.select([x["page"] - 1])
                if one[0].rotation: one[0].remove_rotation()
                one.save(f, garbage=2)
            blocks, _, status, why = run_tables.one_page(f, x["rel"], x["page"], Path(x["rel"]).stem); t = [b for b in blocks if b["type"] == "table"]
            out.append(x | {"status": status, "why": "; ".join(why)[:200], "how": [b.get("how") or "" for b in t], "figure": bool(read_pymupdf.figures(f)), "blocks": task.compact(blocks), "secs": round(time.time() - t0, 2)})
        except Exception as e: out.append(x | {"status": "error", "why": repr(e)[:200], "how": [], "figure": False, "blocks": [], "secs": round(time.time() - t0, 2)})
    f.unlink(missing_ok=True); return out


if __name__ == "__main__":
    workers, cap = int(sys.argv[1]), int(sys.argv[2]); out = HERE / "corpus/read.jsonl"; pool = [json.loads(l) for l in open(HERE / "corpus/pool.jsonl")]
    random.Random(20261225).shuffle(pool); n, order = C.Counter(), []
    for x in pool:
        n[x["family"]] += 1
        if n[x["family"]] <= cap: order.append((n[x["family"]], len(order), x))
    rows, seen, late, first = {(a, b): r for a, b, r in map(json.loads, open(HERE / "corpus/rows.jsonl"))}, set(), [], []
    for *_, x in sorted(order, key=lambda t: t[:2]):
        r = rows[x["rel"], x["page"]]
        if sum(q in seen for q in r) > .5 * len(r) or not r: late.append(x)
        else: seen |= set(r); first.append(x)
    order = first + late; print(len(first), "pages with mostly new rows, then", len(late))
    if (HERE / "corpus/next.jsonl").exists(): order = [json.loads(l) for l in open(HERE / "corpus/next.jsonl")]  # a better order for the later pages, from next_pages.py
    done = {(json.loads(l)["rel"], json.loads(l)["page"]) for l in open(out)} if out.exists() else set()
    todo = [x for x in order if (x["rel"], x["page"]) not in done][:int(sys.argv[3]) if len(sys.argv) > 3 else None]; print(len(order), "pages under the cap,", len(todo), "to read", flush=True); t0, k = time.time(), 0
    with ProcessPoolExecutor(workers) as ex, open(out, "a") as o:
        for got in ex.map(group, [todo[i:i + 8] for i in range(0, len(todo), 8)]):
            o.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in got); o.flush(); k += len(got)
            if k % 400 < 8: print(k, round(time.time() - t0), "s", flush=True)
    print("finished", k, "pages in", round(time.time() - t0), "s")
