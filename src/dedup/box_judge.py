"""Ask a vision model whether the purple box(es) on a PDF page hold exactly one complete table.

    python src/dedup/box_judge.py --provider mock-perfect            # offline, no key, no network
    python src/dedup/box_judge.py --provider mock-noisy --provider mock-yes
    python src/dedup/box_judge.py --live nous:<model-id> --max-calls 40   # real call through the Nous API (needs NOUS_API_KEY); never the default

Test cases come from dedup/split-boxes.json (case 1 by default): each sampled PDF gives one correct case plus deliberately broken
boxes (truncated, oversized, shifted, wrong table, missing piece). The truth of a case is known by construction and cross-checked with a
geometric oracle (row labels inside the box, area close to the real box), so a model's verdict can be scored without a human.
Results go to dedup/box-judge/run-<provider>.json; the React page #/judge shows them. The test suite (src/dedup/test_box_judge.py)
runs everything against mock providers first.
"""
import argparse
import base64
import json
import os
import random
import re
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boxes as fn  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BOXES = ROOT / "dedup" / "split-boxes.json"
OUT = ROOT / "dedup" / "box-judge"
EXT = ROOT / "table-extraction" / "pymupdf"
PURPLE = (0.49, 0.13, 0.81)
DEFECTS = ("truncated", "oversized", "shifted", "wrong_table", "missing_piece", "footnote_missing")
AREA_TOLERANCE = 1.25     # a box more than 25% larger than the real one counts as oversized
API = {"nous": ("https://inference-api.nousresearch.com/v1", "NOUS_API_KEY")}   # OpenAI-compatible; the model id is passed on the command line

PROMPT = """You are checking table detection on a PDF page. A purple rectangle marks where an extraction tool says one table is.
{pages}
The table should contain these rows (the first words of each row's first cell):
{labels}

Answer with JSON only: {{"correct": true|false, "defect": "none"|"truncated"|"oversized"|"shifted"|"wrong_table"|"missing_piece"|"footnote_missing", "reason": "<one sentence>"}}
correct=true only if the purple box(es) together hold exactly that table: every row, the footnote printed directly under it (a table's box always
includes its footnote), nothing cut off, little extra text around it. QR codes and logos near the table do not count as part of it.
truncated = rows at the end are outside the box; shifted = the box starts or ends in the wrong place; oversized = it includes a lot of
unrelated text; wrong_table = it marks a different table; missing_piece = the table continues on another page that has no box;
footnote_missing = every row is inside but the footnote under the table is outside the box."""


# ---------------------------------------------------------------- geometry and the oracle
def toks(t: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", t.lower())


def clip(b: list[float], w: float, h: float) -> list[float]:
    return [max(0.0, b[0]), max(0.0, b[1]), min(w, b[2]), min(h, b[3])]


def table_rect(b: dict) -> list[float]:
    """The table alone: the box down to table_bottom (the footnote lies between table_bottom and the box's bottom edge)."""
    return [b["bbox"][0], b["bbox"][1], b["bbox"][2], b.get("table_bottom", b["bbox"][3])]


def mutate(box: dict, defect: str) -> dict:
    x0, y0, x1, y1 = box["bbox"]
    w, h = box["page_w"], box["page_h"]
    if defect == "truncated":
        nb = [x0, y0, x1, y0 + 0.55 * (y1 - y0)]
    elif defect == "footnote_missing":
        nb = table_rect(box)
    elif defect == "oversized":
        nb = [x0 - 25, y0 - 140, x1 + 25, y1 + 140]
    elif defect == "shifted":
        nb = [x0, y0 + 0.4 * (y1 - y0), x1, y1 + 0.4 * (y1 - y0)]
    else:
        raise ValueError(defect)
    return {**box, "bbox": [round(v, 2) for v in clip(nb, w, h)]}


def area(b: list[float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def words_inside(pdf: Path, boxes: list[dict]) -> list[str]:
    """The words inside the boxes, in reading order, box after box."""
    inside: list[str] = []
    with pymupdf.open(pdf) as doc:
        for b in boxes:
            pg = doc[b["page"] - 1]
            k = pg.rect.width / b["page_w"]
            r = pymupdf.Rect(*[v * k for v in b["bbox"]]) + (-2, -2, 2, 2)
            inside += toks(" ".join(w[4] for w in sorted(pg.get_text("words", clip=r), key=lambda w: (w[5], w[6], w[7]))))
    return inside


def rows_inside(pdf: Path, boxes: list[dict], labels: list[list[str]]) -> int:
    inside = set(words_inside(pdf, boxes))
    return sum(all(t in inside for t in lab) for lab in labels)


def oracle(case: dict) -> bool:
    """Independent truth check: all rows inside the boxes, the same pages as the real table, and no more than 25% extra area."""
    real = case["real_boxes"]
    if [b["page"] for b in case["boxes"]] != [b["page"] for b in real]:
        return False
    if sum(area(b["bbox"]) for b in case["boxes"]) > AREA_TOLERANCE * sum(area(b["bbox"]) for b in real):
        return False
    inside = words_inside(ROOT / case["pdf"], case["boxes"])
    rows = set(inside)
    if not all(all(t in rows for t in lab) for lab in case["labels"]):     # every row
        return False
    return all(fn.has_sequence(inside, seq) for seq in case["footnote_labels"])       # and the footnote


# ---------------------------------------------------------------- test cases
def labels_for(pdf_rel: str, files: list[str]) -> list[list[str]]:
    import csv
    folder = next(d for d in EXT.glob("*/*") if (d / "layout.json").exists() and json.loads((d / "layout.json").read_text())["source"] == pdf_rel)
    out = []
    for f in files:
        with (folder / f"{f}.csv").open(newline="", encoding="utf-8") as fh:
            out += [toks(r[0])[:4] for r in csv.reader(fh) if r and r[0].strip() and toks(r[0])]
    return out


def table_files(pdf_rel: str, boxes: list[dict]) -> list[str]:
    """The extraction files whose page and bbox are the real boxes (a page can hold other tables too)."""
    folder = next(d for d in EXT.glob("*/*") if (d / "layout.json").exists() and json.loads((d / "layout.json").read_text())["source"] == pdf_rel)
    lay = json.loads((folder / "layout.json").read_text())["tables"]
    return [f for f, l in lay.items() if any(l["page"] == b["page"] and l["bbox"] == table_rect(b) for b in boxes)]


def other_table(pdf_rel: str, avoid_pages: list[int]) -> dict | None:
    folder = next(d for d in EXT.glob("*/*") if (d / "layout.json").exists() and json.loads((d / "layout.json").read_text())["source"] == pdf_rel)
    for f, l in json.loads((folder / "layout.json").read_text())["tables"].items():
        if l["page"] not in avoid_pages and l["rows"] >= 3:
            return {"page": l["page"], "bbox": l["bbox"], "page_w": l["page_w"], "page_h": l["page_h"]}
    return None


def build_cases(case: str = "1", n_whole: int = 3, n_split: int = 3, seed: int = 0) -> list[dict]:
    data = json.loads(BOXES.read_text())[case]
    rnd = random.Random(seed)
    whole = sorted(p for p, v in data.items() if v["pieces"] == 1)
    split = sorted(p for p, v in data.items() if v["pieces"] > 1)
    picks = rnd.sample(whole, n_whole) + rnd.sample(split, n_split)
    cases = []
    for pdf in picks:
        real = data[pdf]["boxes"]
        files = table_files(pdf, real)
        labels = labels_for(pdf, files)
        fl = [fn.tail(b["footnote"]) for b in real if b.get("footnote")]
        base = {"pdf": pdf, "case": case, "pieces": len(real), "real_boxes": real, "labels": labels, "footnote_labels": fl}
        short = Path(pdf).stem[-18:]

        def add(kind: str, boxes: list[dict], defect: str | None) -> None:
            cases.append({**base, "id": f"{case}-{short}-{kind}", "kind": kind, "boxes": boxes, "truth": {"correct": defect is None, "defect": defect or "none"}})

        add("good", real, None)
        for d in ("truncated", "oversized", "shifted"):
            add(d, real[:-1] + [mutate(real[-1], d)] if d == "truncated" else [mutate(b, d) for b in real], d)
        if fl:
            k = max(i for i, b in enumerate(real) if b.get("footnote"))
            add("footnote_missing", real[:k] + [mutate(real[k], "footnote_missing")] + real[k + 1:], "footnote_missing")
        if len(real) > 1:
            add("missing_piece", real[:1], "missing_piece")
        ot = other_table(pdf, [b["page"] for b in real])
        if ot:
            add("wrong_table", [ot], "wrong_table")
    return cases


# ---------------------------------------------------------------- rendering and prompt
def render(case: dict, scale: float = 1.0, guide: bool = False) -> list[bytes]:
    """One PNG per page that has a box, with the box drawn in purple. guide=True (the review page only, never the model) also tints the
    footnote part and draws a dashed line where the table ends."""
    out = []
    with pymupdf.open(ROOT / case["pdf"]) as doc:
        for b in case["boxes"]:
            pg = doc[b["page"] - 1]
            k = pg.rect.width / b["page_w"]
            if guide and b["bbox"][1] < b.get("table_bottom", b["bbox"][3]) < b["bbox"][3] - 1:
                tb = b["table_bottom"] * k
                pg.draw_rect(pymupdf.Rect(b["bbox"][0] * k, tb, b["bbox"][2] * k, b["bbox"][3] * k), color=None, fill=PURPLE, fill_opacity=0.12)
                pg.draw_line((b["bbox"][0] * k, tb), (b["bbox"][2] * k, tb), color=PURPLE, width=1.2, dashes="[4 3] 0")
            pg.draw_rect(pymupdf.Rect(*[v * k for v in b["bbox"]]), color=PURPLE, width=3)
            out.append(pg.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png"))
    return out


def build_prompt(case: dict) -> str:
    pages = "Image(s): " + ", ".join(f"page {b['page']}" for b in case["boxes"]) + (" (one table split over these pages)." if case["pieces"] > 1 else ".")
    return PROMPT.format(pages=pages, labels="\n".join("- " + " ".join(l) for l in case["labels"]))


def payload(model: str, case: dict, images: list[bytes]) -> dict:
    content = [{"type": "text", "text": build_prompt(case)}] + [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(i).decode()}} for i in images]
    return {"model": model, "messages": [{"role": "user", "content": content}], "temperature": 0, "max_tokens": 300}


# ---------------------------------------------------------------- verdict parsing and scoring
def parse_verdict(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        v = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(v, dict) or not isinstance(v.get("correct"), bool) or v.get("defect") not in ("none", *DEFECTS):
        return None
    return {"correct": v["correct"], "defect": v["defect"], "reason": str(v.get("reason", ""))[:300]}


def score(results: list[dict]) -> dict:
    n = len(results)
    ok = [r for r in results if r.get("verdict")]
    bad = [r for r in results if not r["truth"]["correct"]]
    good = [r for r in results if r["truth"]["correct"]]
    hit = lambda r: r.get("verdict") and r["verdict"]["correct"] == r["truth"]["correct"]
    per = {}
    for d in DEFECTS:
        rs = [r for r in bad if r["truth"]["defect"] == d]
        if rs:
            per[d] = {"n": len(rs), "flagged": sum(1 for r in rs if r.get("verdict") and not r["verdict"]["correct"]),
                      "named_right": sum(1 for r in rs if r.get("verdict") and r["verdict"]["defect"] == d)}
    return {"n": n, "parsed": len(ok), "parse_failures": sum(1 for r in results if not r.get("verdict") and not r.get("error")),
            "errors": sum(1 for r in results if r.get("error")),
            "accuracy": round(sum(1 for r in results if hit(r)) / n, 3) if n else 0,
            "false_accept": round(sum(1 for r in bad if r.get("verdict") and r["verdict"]["correct"]) / len(bad), 3) if bad else 0,   # bad box passed as correct
            "false_reject": round(sum(1 for r in good if r.get("verdict") and not r["verdict"]["correct"]) / len(good), 3) if good else 0,
            "per_defect": per}


# ---------------------------------------------------------------- providers
class Mock:
    """Offline stand-ins. perfect = the truth; noisy = right 80% of the time; yes = always 'correct'; garbage = unparseable text; boom = raises."""
    def __init__(self, kind: str, seed: int = 1):
        self.kind, self.name, self.rnd = kind, f"mock-{kind}", random.Random(seed)

    def judge(self, case: dict, images: list[bytes]) -> str:
        t = case["truth"]
        if self.kind == "perfect":
            return json.dumps({"correct": t["correct"], "defect": t["defect"], "reason": "mock"})
        if self.kind == "noisy":
            flip = self.rnd.random() < 0.2
            c = (not t["correct"]) if flip else t["correct"]
            return "```json\n" + json.dumps({"correct": c, "defect": "none" if c else (t["defect"] if t["defect"] != "none" else "shifted"), "reason": "mock"}) + "\n```"
        if self.kind == "yes":
            return json.dumps({"correct": True, "defect": "none", "reason": "looks fine"})
        if self.kind == "garbage":
            return "I think the table is probably fine, but I cannot be sure."
        raise RuntimeError("mock provider failure")


class OpenAICompat:
    def __init__(self, vendor: str, model: str):
        self.base, env = API[vendor]
        self.key = os.environ.get(env)
        if not self.key:
            raise SystemExit(f"{env} is not set")
        self.model, self.name = model, f"{vendor}:{model}"

    def judge(self, case: dict, images: list[bytes]) -> str:
        import httpx
        r = httpx.post(f"{self.base}/chat/completions", json=payload(self.model, case, images), headers={"Authorization": f"Bearer {self.key}"}, timeout=180)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


def run(provider, cases: list[dict], max_calls: int | None = None) -> dict:
    results = []
    for i, c in enumerate(cases):
        if max_calls is not None and i >= max_calls:
            break
        rec = {"id": c["id"], "kind": c["kind"], "truth": c["truth"], "verdict": None}
        try:
            text = provider.judge(c, render(c))
            rec["raw"] = text[:500]
            rec["verdict"] = parse_verdict(text)
        except Exception as e:  # noqa: BLE001  one failing case must not stop the run
            rec["error"] = f"{type(e).__name__}: {str(e)[:120]}"
        results.append(rec)
    return {"provider": provider.name, "summary": score(results), "results": results}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", action="append", default=[], help="mock-perfect|mock-noisy|mock-yes|mock-garbage")
    ap.add_argument("--live", action="append", default=[], help="vendor:model-id, e.g. nous:<id>; makes real, billed calls")
    ap.add_argument("--max-calls", type=int)
    ap.add_argument("--case", default="1")
    a = ap.parse_args()
    cases = build_cases(a.case)
    OUT.mkdir(exist_ok=True)
    (OUT / "cases.json").write_text(json.dumps([{k: v for k, v in c.items()} for c in cases]))
    provs = [Mock(p.removeprefix("mock-")) for p in a.provider] + [OpenAICompat(*l.split(":", 1)) for l in a.live]
    for p in provs:
        res = run(p, cases, a.max_calls)
        (OUT / f"run-{re.sub(r'[^A-Za-z0-9._-]+', '_', p.name)}.json").write_text(json.dumps(res, indent=1))
        s = res["summary"]
        print(f"{p.name}: accuracy {s['accuracy']}, false accept {s['false_accept']}, false reject {s['false_reject']}, parse failures {s['parse_failures']}, errors {s['errors']}")
    print(f"{len(cases)} cases")


if __name__ == "__main__":
    main()
