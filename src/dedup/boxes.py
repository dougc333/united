#!/usr/bin/env python3
"""Table bounding boxes with footnotes (Rule 2 in tabledetect.md) for split-table cases.

    bin/py src/dedup/boxes.py    # writes dedup/split-boxes.json
"""
from __future__ import annotations

import csv
import json
import re
import statistics as st
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
EXT = ROOT / "table-extraction" / "pymupdf"

MAX_START_GAP = 14
MAX_LINE_GAP = 6
SMALLER = 0.93


# ---------------------------------------------------------------- footnote finder
def _lines(page) -> list[dict]:
    out = []
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") != 0:
            continue
        for ln in b["lines"]:
            sp = [s for s in ln["spans"] if s["text"].strip()]
            if sp:
                out.append({"bbox": ln["bbox"], "size": max(s["size"] for s in sp), "text": "".join(s["text"] for s in sp).strip()})
    return out


def footnote(page, bbox: list[float], page_w: float) -> dict | None:
    k = page.rect.width / page_w
    x0, y0, x1, y1 = [v * k for v in bbox]
    lines = _lines(page)
    inside = [l["size"] for l in lines if l["bbox"][1] >= y0 - 1 and l["bbox"][3] <= y1 + 1 and l["bbox"][0] >= x0 - 2 and l["bbox"][2] <= x1 + 2]
    if not inside:
        return None
    body = st.median(inside)
    images = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
    below = sorted(
        (l for l in lines if l["bbox"][1] >= y1 - 2 and l["bbox"][0] < x1 and l["bbox"][2] > x0
         and not any(pymupdf.Rect(l["bbox"]).intersects(r) for r in images)),
        key=lambda l: l["bbox"][1],
    )
    got, bottom = [], y1
    for l in below:
        gap = l["bbox"][1] - bottom
        if gap > (MAX_START_GAP if not got else MAX_LINE_GAP) or l["size"] > body * SMALLER:
            break
        got.append(l)
        bottom = max(bottom, l["bbox"][3])
    return {"y1": round(bottom / k + 1.5, 2), "text": " ".join(l["text"] for l in got)} if got else None


def tail(text: str, n: int = 6) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())[-n:]


def has_sequence(tokens: list[str], seq: list[str]) -> bool:
    return bool(seq) and any(tokens[i:i + len(seq)] == seq for i in range(len(tokens) - len(seq) + 1))


# ---------------------------------------------------------------- split-table boxes
def _csv_rows(p: Path) -> int:
    with p.open(newline="", encoding="utf-8") as fh:
        return sum(1 for _ in csv.reader(fh))


def with_footnote(pdf: Path, box: dict) -> dict:
    with pymupdf.open(pdf) as doc:
        fn = footnote(doc[box["page"] - 1], box["bbox"], box["page_w"])
    out = {**box, "table_bottom": box["bbox"][3]}
    if fn:
        out["bbox"] = [box["bbox"][0], box["bbox"][1], box["bbox"][2], max(box["bbox"][3], fn["y1"])]
        out["footnote"] = fn["text"]
    return out


def _toks(t: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", t.lower())


def expected_labels(folder: Path, files: list[str]) -> list[list[str]]:
    out = []
    for f in files:
        with (folder / f"{f}.csv").open(newline="", encoding="utf-8") as fh:
            for row in csv.reader(fh):
                t = _toks(row[0])[:4] if row and row[0].strip() else []
                if t:
                    out.append(t)
    return out


def check(pdf: Path, boxes: list[dict], labels: list[list[str]]) -> dict:
    inside: list[str] = []
    with pymupdf.open(pdf) as doc:
        for b in boxes:
            pg = doc[b["page"] - 1]
            sx = pg.rect.width / b["page_w"]
            r = pymupdf.Rect(*[v * sx for v in b["bbox"]]) + (-2, -2, 2, 2)
            inside += _toks(" ".join(w[4] for w in sorted(pg.get_text("words", clip=r), key=lambda w: (w[5], w[6], w[7]))))
    have = set(inside)
    fns = [tail(b["footnote"]) for b in boxes if b.get("footnote")]
    return {
        "rows_found": sum(all(t in have for t in lab) for lab in labels),
        "rows_expected": len(labels),
        "footnote": None if not fns else all(has_sequence(inside, f) for f in fns),
    }


def main() -> None:
    folders = {json.loads((d / "layout.json").read_text())["source"]: d for d in EXT.glob("*/*") if (d / "layout.json").exists()}
    out: dict[str, dict] = {}
    labels: dict[str, list[list[str]]] = {}
    pending: list[tuple] = []
    missing = 0
    for r in csv.DictReader((ROOT / "split-table-cases.csv").open(encoding="utf-8")):
        d = folders.get(r["pdf_path"])
        first, last, n = int(r["first_page"]), int(r["last_page"]), int(r["table_rows"])
        files: list[str] = []
        if d:
            lay = json.loads((d / "layout.json").read_text())["tables"]
            if r["pieces"] != "1":
                mj = d / "merged" / "merged.json"
                for m in json.loads(mj.read_text())["merged"] if mj.exists() else []:
                    if m["pages"] == [first, last] and len(m["members"]) == int(r["pieces"]):
                        files = m["members"]
                        break
            else:
                files = [f for f, l in lay.items() if l["page"] == first and _csv_rows(d / f"{f}.csv") == n][:1]
            boxes = [
                with_footnote(ROOT / r["pdf_path"], {"page": lay[f]["page"], "bbox": lay[f]["bbox"], "page_w": lay[f]["page_w"], "page_h": lay[f]["page_h"]})
                for f in files if f in lay
            ]
        else:
            boxes = []
        missing += not boxes
        rec = {"pieces": int(r["pieces"]), "boxes": boxes}
        if boxes and d:
            if r["pieces"] == "1" and not labels.get(r["case"]):
                labels[r["case"]] = expected_labels(d, files)
            pending.append((r["case"], r["pdf_path"], rec))
        out.setdefault(r["case"], {})[r["pdf_path"]] = rec
    for c, path, rec in pending:
        if labels.get(c):
            rec["check"] = check(ROOT / path, rec["boxes"], labels[c])
    (ROOT / "dedup" / "split-boxes.json").write_text(json.dumps(out))
    print(f"{sum(len(v) for v in out.values())} PDFs, {missing} without a box")


if __name__ == "__main__":
    main()
