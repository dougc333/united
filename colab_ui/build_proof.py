"""Makes the tab http://localhost:8521/proof and the folder opus_html/. Uses no model. Run it again after new Opus pages:

    /Users/dc/geha/.venv/bin/python build_proof.py

opus_html/<set>/opus_<document>_page-NNN.html   Opus's final version of every page, one file each, unchanged
opus_html/record.json                           which model made which file: only what was written down at the time; "not recorded" otherwise
proof/<document>/page-NNN/colab.html, opus.html the same pages with the errors marked; proof/index.json has the rest of the tab
"""
import collections, hashlib, html as H, json, re, shutil
from pathlib import Path
from lxml import etree, html
import judge as J
from load import tokens

HERE = Path(__file__).resolve().parent; read = lambda f: json.loads(f.read_text()) if f.exists() else {}
CSS = """[data-n]{position:relative;scroll-margin:80px}.e-serious{background:#fbd5d2!important;outline:2px solid #c62828;outline-offset:1px}.e-small{background:#d3f0d8!important;outline:2px solid #1b7a35;outline-offset:1px}
.e-n{display:inline-block;font:700 11px/15px sans-serif;color:#fff;border-radius:3px;padding:0 5px;margin:0 3px 0 0;vertical-align:1px}.e-n.serious{background:#c62828}.e-n.small{background:#1b7a35}
.e-gap{display:inline-block;font:600 12px/18px sans-serif;border:2px dashed;border-radius:3px;padding:0 6px;margin:3px 0}.e-gap.serious{color:#c62828}.e-gap.small{color:#1b7a35}.e-on{box-shadow:0 0 0 5px #ffd54a}"""
BLOCK = {"p", "li", "td", "th", "h1", "h2", "h3", "h4", "footer", "figure", "aside"}


def flat(e): return J.SQUASH(" ".join(e.itertext()))


def wrap(e, words, cls):
    """Marks the exact words inside one element if they stand in one piece of text; otherwise None."""
    pat = re.compile(r"\s+".join(map(re.escape, words.split())))
    for x in e.iter():
        if not isinstance(x.tag, str) or "e-n" in (x.get("class") or ""): continue
        for part in ("text", "tail"):
            if part == "tail" and x is e: continue
            t = getattr(x, part) or ""; m = pat.search(t)
            if not m: continue
            s = etree.Element("span"); s.set("class", cls); s.text = m[0]; s.tail = t[m.end():]
            if part == "text": x.text = t[:m.start()]; x.insert(0, s)
            else: x.tail = t[:m.start()]; x.addnext(s) if False else x.getparent().insert(x.getparent().index(x) + 1, s)
            return s
    return None


def show(path, errors):
    """The page with numbered errors marked. errors: n, serious, shown, printed, block. Sets e["place"]: words, block, missing or none."""
    doc = html.document_fromstring(path.read_text(encoding="utf-8")); art = doc.find(".//article"); ids = {x.get("id"): x for x in art.iter() if x.get("id")}
    for e in sorted(errors, key=lambda e: e["serious"]):  # serious last, so that red wins on a shared block
        kind = "serious" if e["serious"] else "small"; shown, b = e["shown"].strip(), ids.get(e["block"]); q = J.SQUASH(shown); hit = None
        if q:
            all_ = [x for x in (b if b is not None else art).iter() if x.tag in BLOCK and q in flat(x)] or [x for x in art.iter() if x.tag in BLOCK and q in flat(x)]
            hit = min(all_, key=lambda x: len(flat(x)), default=None)
        target = hit if hit is not None else b
        badge = etree.Element("span"); badge.set("class", f"e-n {kind}"); badge.text = str(e["n"])
        if not q and target is not None or target is not None and target.tag == "figure":  # something is missing here
            gap = etree.Element("div"); gap.set("class", f"e-gap {kind}"); gap.set("data-n", str(e["n"])); gap.text = f"{e['n']}  missing here: {' '.join(e['printed'].split())[:90] or 'see the list'}"
            top = target
            while top.getparent() is not None and top.getparent().tag in ("tr", "tbody", "table", "ul", "ol", "li"): top = top.getparent()
            gap.tail, top.tail = top.tail, None; top.getparent().insert(top.getparent().index(top) + 1, gap); e["place"] = "missing"; continue
        if target is None: e["place"] = "none"; continue
        s = wrap(target, shown, f"e-{kind}") if q and target.tag != "table" else None
        if s is not None: s.set("data-n", str(e["n"])); badge.tail, s.text = s.text, None; s.insert(0, badge); e["place"] = "words"; continue
        old = [c for c in (target.get("class") or "").split() if not c.startswith("e-")]; target.set("class", " ".join([*old, f"e-{kind}"])); target.set("data-n", (target.get("data-n", "") + " " + str(e["n"])).strip())
        inner = next((x for x in target.iter("td", "th", "li")), target) if target.tag in ("table", "ul", "ol") else target
        badge.tail, inner.text = inner.text, None; inner.insert(0, badge); e["place"] = "block"
    st = etree.SubElement(doc.find("head"), "style"); st.text = CSS
    return "<!doctype html>\n" + html.tostring(doc, encoding="unicode")


def record(folder, k, name, set_):
    """What was written down when the page was made. Nothing is filled in afterwards."""
    tries = [read(f) for f in sorted((folder / k).glob("try-*.json"), key=lambda f: int(f.stem[4:]))]; final = (folder / k / "page.html").read_text(encoding="utf-8")
    used = next((n for n in range(len(tries), 0, -1) if tries[n - 1].get("blocks") == read(folder / k / "blocks.json")), None)
    say = "not recorded"
    return {"file": f"opus_html/{set_}/{name}", "page": k, "sha256": hashlib.sha256(final.encode()).hexdigest(), "final_is_try": used, "run_folder": str(folder.relative_to(HERE)),
            "tries": [{"try": n, "model_asked_for": t.get("model", say), "model_that_answered": t.get("answered_by") or say, "instructions": t.get("prompt") or say, "read_at": t.get("at") or say, "checked_at": (t.get("judge") or {}).get("at", say), "checked_by": (t.get("judge") or {}).get("model", say),
                       "tokens": {x: y for x, y in t["tokens"].items() if x in ("in", "out")} if t.get("tokens") else say} for n, t in enumerate(tries, 1)]}


def main():
    out, box = HERE / "opus_html", HERE / "proof"; REC = {}
    for set_, folders in (("test", ["test"]), ("hard", ["hard-final", "hard"])):
        (out / set_).mkdir(parents=True, exist_ok=True)
        for k in read(HERE / f"claude/{set_}/summary.json"):
            folder = next(HERE / "claude" / f for f in folders if (HERE / "claude" / f / k / "page.html").exists()); name = f"opus_{k.replace('/', '_')}.html"
            shutil.copyfile(folder / k / "page.html", out / set_ / name); REC[f"{set_}/{k}"] = record(folder, k, name, set_)
    (out / "record.json").write_text(json.dumps({"note": "Only what was written down when each page was made. The model is the one asked for by its exact id; which model answered, the version of the instructions and the time of reading were not written down for pages made before 1:30 PM Pacific on 25 December 2026. checked_at is the time of the check that followed the reading.", "files": REC}, ensure_ascii=False, indent=1))
    B, first, final, strict, S = read(HERE / "bench/test.json")["rows"], read(HERE / "judge/test.json"), read(HERE / "judge/test-claude.json"), read(HERE / "judge/demo-strict.json"), read(HERE / "claude/test/summary.json")
    P = {f"{p['document']}/page-{p['page']:03d}": p for p in read(HERE / "data/test/index.json")["pages"]}; by = collections.defaultdict(list); pages = []; bad = lambda v: [i for i in v["issues"] if i.get("serious") and i["check"] != "false"]
    for r in B: by[r["key"]].append(r)
    for k, s in S.items():
        if s["group"] == "left out by dc": continue
        p, d = P[k], box / k; d.mkdir(parents=True, exist_ok=True); I = {i["id"]: i for i in first[k]["issues"]}; O = {i["id"]: i for i in final[k]["issues"]}; rows = sorted(by[k], key=lambda r: not r["serious"]); C, L = [], []
        was = rows[0]["was"] if rows else "after" if (HERE / "data/test" / k / "after.html").exists() else "before"
        for r in rows:
            i = (I if r["kind"] == "colab" else O).get(r["id"].split("|")[1].removeprefix("new-"), {}); hit = re.search(r'<div class="b hit"[^>]*><small>(.*?)</small>(.*?)</div>(?=<div class="b"|$)', r["opus"], re.S)
            e = {"serious": r["serious"], "about": r["question"], "why": r["why"], "printed": r["printed"], "shown": i.get("shown", ""), "block": i.get("block", ""), "boxes": r["boxes"], "outcome": r["outcome"], "by": r["by"], "because": r["because"], "you_said_no": r["you_said_no"]}
            if r["kind"] == "colab":
                e["n"] = len(C) + 1; C.append(e); t = html.fromstring(f"<div>{hit[2]}</div>").text_content() if hit else ""; e["opus_text"] = " ".join(t.split())[:260]
                if r["outcome"] == "still there": L.append({**{x: e[x] for x in ("serious", "about", "why", "printed")}, "shown": r["printed"], "block": "", "from": e["n"]})
            else: L.append({x: e[x] for x in ("serious", "about", "why", "printed", "shown", "block")})
        for n, e in enumerate(L, 1): e["n"] = n
        (d / "colab.html").write_text(show(HERE / "data/test" / k / f"{was}.html", C), encoding="utf-8"); (d / "opus.html").write_text(show(HERE / "claude/test" / k / "page.html", L), encoding="utf-8")
        T = [strict.get(f"{k}|opus {n}") for n in range(1, s["tries"] + 1)]; R = REC[f"test/{k}"]; tries = [read(f) for f in sorted((HERE / "claude/test" / k).glob("try-*.json"))]; used = R["final_is_try"] or s["tries"]
        why1 = {}  # serious errors of the first try, from either check
        for i in [*(bad(T[0]) if T[0] else []), *(bad(tries[0]["judge"]) if s["tries"] > 1 else [])]: why1.setdefault(i["question"], i["why"])
        st = strict.get(f"{k}|opus {used}"); cs = strict.get(f"{k}|colab"); code = tries[used - 1]["code"]
        pages.append({"key": k, "document": p["document"], "page": p["page"], "title": p["title"], "rel_path": p["rel_path"], "size": p["size"], "language": p["language"], "was": was, "colab": C, "opus": L, "first_try": list(why1.values()) if s["tries"] > 1 else [], "tries": s["tries"], "used": used,
                      "strict": None if not st else {"serious": len(bad(st)), "at": st["at"], "model": st["model"]}, "check": {"serious": len(bad(final[k])), "at": final[k]["at"], "model": final[k]["model"]}, "colab_strict": None if not cs else len(bad(cs)),
                      "code": {**code, "words": len(tokens(html.document_fromstring((HERE / "claude/test" / k / "page.html").read_text(encoding="utf-8")).find(".//article").text_content()))}, "record": R})
    pages.sort(key=lambda p: (-sum(e["serious"] for e in p["colab"]), -len(p["colab"]), p["title"], p["page"])); (box / "index.json").write_text(json.dumps({"pages": pages}, ensure_ascii=False))
    pl = collections.Counter((w, e["place"]) for p in pages for w in ("colab", "opus") for e in p[w]); n = lambda f: sum(map(f, pages))
    print(len(REC), "Opus files;", len(pages), "pages in the tab; marks", dict(pl)); print("serious Colab", n(lambda p: sum(e["serious"] for e in p["colab"])), "Opus", n(lambda p: sum(e["serious"] for e in p["opus"])), "small left", n(lambda p: len(p["opus"])), "| stricter check on", n(lambda p: bool(p["strict"])), "serious there", n(lambda p: (p["strict"] or {}).get("serious", 0)), "| no final try known", sum(not r["final_is_try"] for r in REC.values()), "| corrected", n(lambda p: p["tries"] > 1))


if __name__ == "__main__": main()
