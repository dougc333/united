"""The stricter check (judge.SYSTEM_TABLES) on the 32 pages of the management page, the same for every version. Results: judge/demo-strict.json

    /Users/dc/geha/.venv/bin/python strict_check.py        finished versions are skipped; --others: the other English pages Opus read
"""
import hashlib, json, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from lxml import html
import judge as J
from claude_fix import breaks

HERE = Path(__file__).resolve().parent


def versions(others=False):
    """{page|version: article}: Colab's result, and every Opus try."""
    S = json.loads((HERE / "claude/test/summary.json").read_text()); out = {}
    art = lambda s: html.document_fromstring(s).find(".//article")
    for k, v in S.items():
        if (v["group"] not in ("colab wrong", "left out by dc")) != others: continue
        if others:  # the other pages Opus read: only its own versions, English pages only
            for g in sorted((HERE / "claude/test" / k).glob("try-*.json")):
                t = json.loads(g.read_text())
                if t["language"] == "en": out[f"{k}|opus {g.stem[4:]}"] = art(breaks(t["html"]))
            continue
        f = HERE / "data/test" / k / "after.html"
        if f.exists() and not k.startswith("HRA_"): out[f"{k}|colab"] = art(f.read_text(encoding="utf-8"))
        for g in sorted((HERE / "claude/test" / k).glob("try-*.json")): out[f"{k}|opus {g.stem[4:]}"] = art(breaks(json.loads(g.read_text())["html"]))
    return out


def main():
    out = HERE / "judge/demo-strict.json"; have = json.loads(out.read_text()) if out.exists() else {}; judge, lock, bad = J.Judge(), threading.Lock(), []
    pages = {f"{p['document']}/page-{p['page']:03d}": p for p in json.loads((HERE / "data/test/index.json").read_text())["pages"]}; V = versions("--others" in sys.argv)
    def work(j):
        sign = hashlib.sha256((J.SYSTEM_TABLES + J.plain(V[j])).encode()).hexdigest()[:16]
        if have.get(j, {}).get("sign") == sign: return
        try: v = {**J.one(judge, pages[j.split("|")[0]], V[j], look=True), "sign": sign}
        except J.PlanUsed: return
        except Exception as e: bad.append(f"{j}: {type(e).__name__}: {str(e)[:200]}"); return
        with lock: have[j] = v; out.write_text(json.dumps(have, ensure_ascii=False, indent=1))
    with ThreadPoolExecutor(8) as ex: list(ex.map(work, V))
    real = lambda j: [i for i in have[j]["issues"] if i.get("serious") and i["check"] != "false"]
    main_ = {j for j in V if json.loads((HERE / "claude/test/summary.json").read_text())[j.split("|")[0]]["group"] == "colab wrong"}
    for w in ("colab", "opus 1", "opus 2"):
        r = [j for j in V if j.endswith("|" + w) and j in have and (j in main_ or "--others" in sys.argv)]; print(w, len(r), "versions; serious", sum(len(real(j)) for j in r), "on", sum(bool(real(j)) for j in r), "pages")
    for j in V:
        if "opus" in j and j in have and real(j):
            print(j[-30:] if 0 else j, pages[j.split("|")[0]]["language"])
            for i in real(j): print("    ", i["question"], i["check"], "|", i["printed"][:70], "|", i["shown"][:70], "|", i["why"][:220])
    print([(j[:40]) for j in V if j.endswith("colab") and j in have and not real(j)]); print(bad, f"{judge.used:.0%}", judge.stop)


if __name__ == "__main__": main()
