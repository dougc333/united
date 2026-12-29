"""The score of the readers: the share of printed providers that are read fully right.

    bin/py providers/score.py sets                 draw the dev and test pages once (providers/score/sets.json); never drawn again
    bin/py providers/score.py run full-all dev     score the results of a run on a set
    bin/py providers/score.py compare full-all v3-all dev      two scores side by side; refused when they don't cover the same pages

A provider is fully right when name, NPI, address, city, state, ZIP and phone all match the PDF. Automatically this is judged by a second,
unrelated PDF reader (pdfium): it must find the same fields, whole and in the same order, in the same column. A provider that is printed but was not
read counts as wrong, and so does every provider on a page where nothing was read. A person's review of the test pages is the stronger measure.
"""
from __future__ import annotations

import ctypes
import gzip
import json
import random
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf
import pypdfium2 as pdfium
import pypdfium2.raw as raw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reader  # noqa: E402
import steps  # noqa: E402

HOME = Path(__file__).resolve().parent / "score"
SETS = HOME / "sets.json"
TEST = {"3 columns": 140, "5 columns": 80, "4 columns": 60, "New Jersey dentists": 20}
FIRST = {"3 columns": 20, "5 columns": 20, "4 columns": 20}
DEV = {"3 columns": 1200, "5 columns": 500, "4 columns": 300, "New Jersey dentists": 150}


def flat(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def page_text(doc, pdf, num: int, layout: str) -> tuple[str, dict]:
    """The text of the list on a page in the order it is stored in the PDF, by pdfium: without page head and foot, and without raised note numbers.

    -> letters and digits only, and for each place where a printed line starts its style: (bold, size, distance to the line before)."""
    p = reader.read(doc, num, layout)
    if p.kind != "list" or p.layout in ("vendors", ""):
        return "", {}
    H, tp = doc[num - 1].rect.height, pdf[num - 1].get_textpage()
    low, high, out, lines = H - p.body[3], H - p.body[1], [], {}
    left, bottom, right, top, flags = *(ctypes.c_double() for _ in range(4)), ctypes.c_int()
    font, was_y, was_x = ctypes.create_string_buffer(120), None, 0.0
    for i in range(tp.count_chars()):
        c = chr(raw.FPDFText_GetUnicode(tp, i)).lower()
        size = raw.FPDFText_GetFontSize(tp, i)
        if not c.isalnum() or not c.isascii() or size < 5.5:
            continue
        raw.FPDFText_GetCharBox(tp, i, left, right, bottom, top)
        if not low < (top.value + bottom.value) / 2 < high:
            continue
        y = bottom.value
        if was_y is None or left.value < was_x - 2 or abs(y - was_y) > 5:
            raw.FPDFText_GetFontInfo(tp, i, font, 120, flags)
            lines[len(out)] = (b"Bold" in font.value, round(size, 1), round(was_y - y, 1) if was_y is not None else 999)
        was_y, was_x = y, left.value
        out.append(c)
    return "".join(out), lines


SEX_FIRST = re.compile(r"^\((?:M|F|X|U|N|NB)\)|^B$")                # the end of a person's name, read as the start of the group


def fits(r: dict, text: str, at: int, lines: dict) -> tuple[str, int]:
    """Is the provider r printed at this place, whole and with nothing left over? -> "" or what does not fit, and how far it got."""
    if at not in lines:
        return "first word", 0
    pos, done = at, 0
    if not r["more_address"]:
        before = max((k for k in lines if k < at), default=None)
        if before is not None and lines[before][:2] == lines[at][:2] and lines[at][0] and 0 < lines[at][2] < lines[at][1] * 1.4:
            return "a line of the name is missing", 1
        pos += len(flat(r["name"]))
        parts = [("group", ("", "groupname"), flat(r["group"])), ("provider ID", ("providerid", "provider", ""), flat(r["provider_id"])), ("npi", ("npi",), r["npi"])]
        for what, labels, v in parts:
            if not v:
                continue
            for lab in labels:
                skip = re.match(r"(?:amhtier\d?|fqhc.{0,60}?|pcpid.{0,20}?)(?=" + lab + v + ")", text[pos:pos + 200])
                k = pos + (skip.end() if skip else 0)
                if text.startswith(lab + v, k):
                    if what != "npi" and k not in lines:
                        return "name and group", 2
                    pos = k + len(lab + v)
                    done += 1
                    break
            else:
                return what, 2 + done
        if SEX_FIRST.match(r["group"]):
            return "name and group", 2
        lic = re.match(r"statelicense", text[pos:])
        if lic:
            v = flat(r["license"])
            if not text.startswith("statelicense" + v, pos):
                return "license", 5
            pos += len("statelicense" + v)
    if r["address"]:
        a = flat(r["address"])
        if not text.startswith(a, pos):
            return "address", 6
        pos += len(a)
    c = flat(r["city"] + r["state"] + r["zip"])
    if c:
        if not text.startswith(c, pos):
            return "city, state, ZIP" if r["address"] else "address", 7
        pos += len(c)
    ph = re.sub(r"\D", "", r["phone"])[-10:]
    if ph:
        k = text.find(ph, pos, pos + 16)
        if k < 0 or text[pos:k] not in ("", "1", "phone"):
            return "phone", 8
    elif re.match(r"(?:1|phone)?[2-9]\d{9}", text[pos:]) and c:
        return "phone", 8
    if not r["npi"] and not r["more_address"] and re.search(r"npi\d{10}", text[at:pos]):
        return "npi", 9
    return "", 10


def judge(rows: list[dict], text: str, lines: dict) -> list[str]:
    """For each row "" when all main fields are confirmed in the text, or what is not. Every printed place confirms one row only."""
    out, used, place, parent = [], set(), {}, None
    todo = [i for i, r in enumerate(rows) if not r["more_address"]]
    out = [""] * len(rows)
    for i in todo:
        r, key, best = rows[i], flat(rows[i]["name"]), ("name", -1)
        k = text.find(key) if key else -1
        while k >= 0:
            if k not in used:
                why, far = fits(r, text, k, lines)
                if not why:
                    used.add(k)
                    place[i], best = k, ("", 10)
                    break
                if far > best[1]:
                    best = (why, far)
            k = text.find(key, k + 1)
        out[i] = best[0]
    for i, r in enumerate(rows):
        if not r["more_address"]:
            parent = i
            continue
        key, best = flat(r["address"] + r["city"]), ("address", -1)
        k = text.find(key) if key else -1
        while k >= 0:
            if k not in used:
                why, far = fits(r, text, k, lines)
                if not why and parent is not None and parent in place:           # its provider must be the last name printed before it
                    last = max((p for p in place.values() if p < k), default=-1)
                    why, far = ("belongs to another provider", 9) if last != place[parent] else ("", 10)
                if not why:
                    used.add(k)
                    best = ("", 10)
                    break
                if far > best[1]:
                    best = (why, far)
            k = text.find(key, k + 1)
        out[i] = best[0]
    return out


def text_for(doc, pdf, n: int, layout: str) -> tuple[str, dict]:
    """The page and the start of the next one, because a provider can go on over the page end."""
    text, lines = page_text(doc, pdf, n, layout)
    if n < len(doc):
        t2, l2 = page_text(doc, pdf, n + 1, layout)
        lines |= {k + len(text): v for k, v in l2.items()}
        text += t2
    return text, lines


def score_document(run: str, path: str, pages: list[int]) -> list[dict]:
    f = steps.file_of(run, path)
    with gzip.open(f, "rt") as h:
        d = json.load(h)
    rows, checks = defaultdict(list), {c["page"]: c for c in d["checks"]}
    for r in d["rows"]:
        rows[r["page"]].append(r)
    full = str(steps.ROOT / path)
    doc, pdf, out = pymupdf.open(full), pdfium.PdfDocument(full), []
    for n in pages:
        c = checks.get(n)
        if not c:
            continue
        m, p = c["missed"], c["printed"]
        missed = max(m.get("npi", 0), m.get("zip", 0)) if p.get("npi") or p.get("zip") else m.get("phone", 0)
        mine, why = rows[n], []
        if mine and mine[0]["layout"] not in ("table", "vendors", "New Jersey dentists"):        # there only the simpler checks: the PDF stores these lists in another order
            why = judge(mine, *text_for(doc, pdf, n, d["layout"]))
        else:
            why = ["" for _ in mine]
        why = [w or "; ".join(steps.row_problems(r)) for w, r in zip(why, mine)]
        out.append({"path": path, "page": n, "layout": d["layout"], "printed": len(mine) + missed, "found": len(mine), "right": sum(not w for w in why),
                    "why": [(i, w) for i, w in enumerate(why) if w], "missed": missed})
    return out


def run_with(run: str, path: str) -> str:
    """The documents outside the directories have a run of their own: extra-full-all beside full-all, extra-v3 beside v3-all."""
    for r in (run, "extra-" + run, "extra-" + run.removesuffix("-all")):
        if steps.file_of(r, path).exists():
            return r
    raise SystemExit(f"{path} is on the list but was not read in {run} or its extra run: no score without it")


def compare(a: str, b: str, which: str) -> None:
    """Two saved scores side by side, only if they cover exactly the same pages."""
    A, B = (json.loads((HOME / f"{r}_{which}.json").read_text()) for r in (a, b))
    pages = [{(x["path"], x["page"]) for x in s["pages"]} for s in (A, B)]
    if pages[0] != pages[1]:
        raise SystemExit(f"not comparable: {a} has {len(pages[0])} pages, {b} has {len(pages[1])}, and {len(pages[0] ^ pages[1])} are only in one of them")
    print(f"{which}, the same {len(pages[0])} pages")
    for l in A["layouts"]:
        x, y = A["layouts"][l], B["layouts"][l]
        print(f'  {l}: {a} {x["right"]} of {x["printed"]}, {b} {y["right"]} of {y["printed"]}')
    print("  all:", *(f'{r} {sum(v["right"] for v in s["layouts"].values())} of {sum(v["printed"] for v in s["layouts"].values())}' for r, s in ((a, A), (b, B))))


def score(run: str, which: str, workers: int = 4) -> dict:
    sets = json.loads(SETS.read_text())
    by = defaultdict(list)
    for x in sets[which]:
        by[x["path"]].append(x["page"])
    got = []
    with ProcessPoolExecutor(workers) as ex:
        for part in ex.map(score_document, [run_with(run, p) for p in by], by, by.values()):
            got += part
    lost = {(x["path"], x["page"]) for x in sets[which]} ^ {(x["path"], x["page"]) for x in got}
    if lost:
        raise SystemExit(f"{len(lost)} pages of the {which} set have no result in {run}: no score without them")
    size = sets["layout_pages"]
    out = {"run": run, "set": which, "layouts": {}}
    for l in {g["layout"] for g in got}:
        g = [x for x in got if x["layout"] == l]
        printed, found, right = (sum(x[k] for x in g) for k in ("printed", "found", "right"))
        docs = defaultdict(lambda: [0, 0])
        for x in g:
            docs[x["path"]][0] += x["right"]
            docs[x["path"]][1] += x["printed"]
        out["layouts"][l] = {"pages": len(g), "printed": printed, "found": found, "right": right, "score": right / max(1, printed), "found_share": found / max(1, printed),
                             "right_when_found": right / max(1, found), "why": Counter(w for x in g for _, w in x["why"]).most_common(), "missed": printed - found,
                             "worst": sorted((round(a / b, 3), p.split("/")[-1]) for p, (a, b) in docs.items() if b)[:5]}
    w = {l: size[l] * v["printed"] / max(1, v["pages"]) for l, v in out["layouts"].items()}        # printed providers each layout stands for
    out["score"] = sum(w[l] * v["score"] for l, v in out["layouts"].items()) / sum(w.values())
    out["pages"] = got
    return out


# ---------------------------------------------------------------- the page sets
def families(npis: dict[str, set]) -> list[list[str]]:
    """Documents that print many of the same providers belong together: the same region under another plan must not be in both sets."""
    up = {p: p for p in npis}

    def top(p):
        while up[p] != p:
            p = up[p]
        return p

    ps = sorted(npis)
    for i, a in enumerate(ps):
        for b in ps[i + 1:]:
            small = min(len(npis[a]), len(npis[b]))
            if small and len(npis[a] & npis[b]) >= .5 * small:
                up[top(a)] = top(b)
    out = defaultdict(list)
    for p in ps:
        out[top(p)].append(p)
    return sorted(out.values())


def facts(arg) -> tuple:
    """Of one read document: its NPIs (or names, where no NPIs are printed) and its pages with providers on them, read or not."""
    run, path = arg
    with gzip.open(steps.file_of(run, path), "rt") as h:
        d = json.load(h)
    pages = [c["page"] for c in d["checks"] if c["rows"] or c["printed"].get("npi") or c["printed"].get("zip")]
    return path, d["layout"], {r["npi"] or flat(r["name"]) + r["zip"] for r in d["rows"]} - {""}, pages


def draw(run: str = "full-all") -> dict:
    """Split the documents by family, a third for test, then draw pages: at most a few from one document. Pages seen while the readers were written stay out of test."""
    todo = [(r, p) for r in (run, "extra-" + run) for p in steps.documents() if steps.file_of(r, p).exists()]
    with ProcessPoolExecutor(4) as ex:
        got = [g for g in ex.map(facts, todo) if g[1] in TEST and g[3]]
    seen = {(r[0], r[1]) for db in ("sample", "extra") for r in sqlite3.connect(steps.OUT / db / "providers.db").execute("select path,page from pages")}
    reviews = steps.ROOT / "provider_review/reviews/reviews.jsonl"
    seen |= {(x["path"], x["page"]) for x in map(json.loads, reviews.read_text().splitlines())}
    layout, pages = {g[0]: g[1] for g in got}, {g[0]: g[3] for g in got}
    fam, rnd = families({g[0]: g[2] for g in got}), random.Random(steps.SEED)
    out = {"run": run, "families": len(fam), "layout_pages": Counter(), "dev": [], "test": [], "documents": {"dev": [], "test": []}}
    for g in got:
        out["layout_pages"][g[1]] += len(g[3])
    for l in TEST:
        if l == "New Jersey dentists":                         # all list the same dentists, so here only documents are kept apart
            fam = [[p] for p in layout if layout[p] == l]
        mine = [f for f in fam if Counter(layout[p] for p in f).most_common(1)[0][0] == l]
        rnd.shuffle(mine)
        total, taken, test = sum(len(pages[p]) for f in mine for p in f), 0, []
        for f in mine:                                         # families until a third of the pages is reached; a family that is too big stays in dev
            n = sum(len(pages[p]) for p in f)
            if taken + n <= total * .36:
                test += f
                taken += n
        dev = [p for f in mine for p in f if p not in test]
        for which, docs, want in (("test", test, TEST[l]), ("dev", dev, DEV[l])):
            free = {p: [n for n in pages[p] if which == "dev" or (p, n) not in seen] for p in docs}
            for p in free:
                rnd.shuffle(free[p])
            chosen, order = [], [p for p in docs for _ in free[p]]
            rnd.shuffle(order)
            most, used = max(4, 3 * want // max(1, len(docs))), Counter()
            for p in order:                                     # big documents come up more often, but none fills the set
                if len(chosen) < want and used[p] < most and free[p]:
                    chosen.append({"path": p, "page": free[p].pop(), "layout": l})
                    used[p] += 1
            for k, x in enumerate(chosen):
                x["first"] = which == "test" and k < FIRST.get(l, 0)
            out[which] += chosen
            out["documents"][which] += sorted(docs)
    return out


def main() -> None:
    if sys.argv[1] == "sets":
        if SETS.exists():
            sys.exit("sets.json is there already; the test pages are drawn only once")
        HOME.mkdir(exist_ok=True)
        s = draw()
        SETS.write_text(json.dumps(s, indent=1))
        print(s["families"], "families", dict(s["layout_pages"]))
        for w in ("dev", "test"):
            print(w, len(s["documents"][w]), "documents", Counter(x["layout"] for x in s[w]), "from", len({x["path"] for x in s[w]}), "documents")
        return
    if sys.argv[1] == "compare":
        compare(*sys.argv[2:5])
        return
    run, which = sys.argv[2], sys.argv[3]
    s = score(run, which)
    (HOME / f"{run}_{which}.json").write_text(json.dumps(s))
    print(f'{which}: {s["score"]:.2%} of printed providers fully right')
    for l, v in s["layouts"].items():
        print(f'  {l}: {v["right"]} of {v["printed"]} right ({v["score"]:.2%}), {v["missed"]} missed, {v["pages"]} pages;', "why:", v["why"][:8], "lowest:", v["worst"][:3] if which == "dev" else "")


if __name__ == "__main__":
    main()
