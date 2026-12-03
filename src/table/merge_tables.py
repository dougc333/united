#!/usr/bin/env python3
"""Join tables that continue across a page break, and list the PDF path of every extracted table.

    bin/py src/table/merge_tables.py            # both engines, all PDFs with layout.json
    bin/py src/table/merge_tables.py --engine pymupdf --limit 5

Reads table-extraction/<engine>/<group>/<pdf>/ (tables.json + layout.json + the csv files, from extract_tables.py) and
writes, for every PDF where a table continues onto the next page:

    table-extraction/<engine>/<group>/<pdf>/merged/m<first>-<last>-<n>.{csv,html,md}   (+ merged.json)

The per-page files are left as they are. Also writes table-extraction/index.{csv,json}: one row per PDF with its path.

A table B continues table A when A is the last table on page p, B is the first table on page p+1, and
  - both have the same number of columns,
  - A ends in the bottom BOTTOM of its page and B starts in the top TOP of its page (so page breaks, not mid-page tables),
  - their left and right edges agree within TOL of the page width.
A chain keeps extending while the same holds for the next page. When B's first row repeats the chain's first row (a header
repeated on every page) it is dropped; so is Docling's placeholder header "0,1,2,...". Rows are otherwise appended
unchanged, so a row that wraps over the page break stays two rows. Thresholds are heuristics, not verified per document;
merged.json records the member files, so a wrong join can be traced.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_tables import OUT, ROOT, to_csv, to_html, to_md  # noqa: E402

BOTTOM, TOP, TOL = 0.80, 0.20, 0.06
ENGINES = ("pymupdf", "docling", "mineru")
BOTH = ("pymupdf", "docling")          # what engine="both" means


def norm(row: list[str]) -> list[str]:
    return [re.sub(r"\s+", " ", c).strip().lower() for c in row]


def read_rows(folder: Path, file: str, engine: str) -> list[list[str]]:
    with (folder / f"{file}.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    if engine == "docling" and rows and rows[0] == [str(i) for i in range(len(rows[0]))]:
        rows = rows[1:]  # Docling's placeholder header when it found no column headings
    return rows


def repeated_header_rows(head: list[list[str]], start: list[list[str]]) -> int:
    """How many leading rows of a continuation page repeat a block of 1-3 rows from the top of the chain's first page
    (a column header, possibly two rows high, printed again on each page). 0 if none."""
    for k in (3, 2, 1):
        if len(start) >= k and any(start[:k] == head[i:i + k] and any(any(c for c in r) for r in start[:k]) for i in range(len(head) - k + 1)):
            return k
    return 0


def continues(a: dict, b: dict) -> bool:
    if a["cols"] != b["cols"] or b["page"] != a["page"] + 1:
        return False
    if a["bbox"][3] < BOTTOM * a["page_h"] or b["bbox"][1] > TOP * b["page_h"]:
        return False
    tol = TOL * a["page_w"]
    return abs(a["bbox"][0] - b["bbox"][0]) <= tol and abs(a["bbox"][2] - b["bbox"][2]) <= tol


def chains(layout: dict) -> list[list[str]]:
    """Lists of table file names (consecutive pages) that form one table; only chains of 2+ are returned."""
    by_page: dict[int, list[str]] = defaultdict(list)
    for f, l in layout.items():
        by_page[l["page"]].append(f)
    for p in by_page:
        by_page[p].sort(key=lambda f: layout[f]["bbox"][1])
    out, used = [], set()
    for page in sorted(by_page):
        for start in by_page[page]:
            if start in used:
                continue
            chain = [start]
            while True:
                last = chain[-1]
                nxt = by_page.get(layout[last]["page"] + 1)
                if not nxt or by_page[layout[last]["page"]][-1] != last or not continues(layout[last], layout[nxt[0]]):
                    break
                chain.append(nxt[0])
            if len(chain) > 1:
                used.update(chain)
                out.append(chain)
    return out


def merge_pdf(engine: str, folder: Path) -> dict | None:
    lay_path = folder / "layout.json"
    if not lay_path.exists() or not (folder / "tables.json").exists():
        return None
    lay = json.loads(lay_path.read_text())
    layout = lay["tables"]
    merged_dir = folder / "merged"
    if merged_dir.exists():
        shutil.rmtree(merged_dir)
    result = {"source": lay["source"], "source_pdf": lay["source_pdf"], "merged": []}
    for n, chain in enumerate(chains(layout)):
        rows, dropped = read_rows(folder, chain[0], engine), 0
        head = [norm(r) for r in rows[:5]]
        for f in chain[1:]:
            more = read_rows(folder, f, engine)
            while more:
                k = repeated_header_rows(head, [norm(r) for r in more[:3]])
                if k:
                    more, dropped = more[k:], dropped + k
                elif not any(c.strip() for c in more[0]):
                    more, dropped = more[1:], dropped + 1
                else:
                    break
            rows += more
        first, last = layout[chain[0]]["page"], layout[chain[-1]]["page"]
        base = f"m{first:04d}-{last:04d}-{n}"
        merged_dir.mkdir(exist_ok=True)
        (merged_dir / f"{base}.csv").write_text(to_csv(rows), encoding="utf-8")
        (merged_dir / f"{base}.html").write_text(to_html(rows), encoding="utf-8")
        (merged_dir / f"{base}.md").write_text(to_md(rows), encoding="utf-8")
        result["merged"].append({"file": base, "pages": [first, last], "members": chain, "rows": len(rows),
                                 "cols": layout[chain[0]]["cols"], "repeated_header_rows_dropped": dropped})
    if result["merged"]:
        (merged_dir / "merged.json").write_text(json.dumps(result, indent=1))
    return result


def postprocess(engine: str = "both", limit: int | None = None) -> None:
    """Join tables across page breaks for the engine(s) and write the PDF index. Called at the end of extract_tables.py."""
    a = argparse.Namespace(engine=engine, limit=limit)
    scan = {(r["group"], re.sub(r"[^\w.\-]+", "_", r["document_id"])[:120]): r
            for r in json.loads((ROOT / "pymupdf-table-scan" / "pdfs-with-tables.json").read_text())}
    index: dict[tuple, dict] = {}
    stats: dict[str, Counter] = {e: Counter() for e in ENGINES}
    spans: dict[str, list[int]] = {e: [] for e in ENGINES}
    for eng in (BOTH if a.engine == "both" else (a.engine,)):
        dirs = sorted(p.parent for p in (OUT / eng).glob("*/*/tables.json"))[: a.limit]
        for folder in dirs:
            group, doc = folder.parent.name, folder.name
            res = merge_pdf(eng, folder)
            s = stats[eng]
            if res is None:
                s["no layout.json yet"] += 1
                continue
            s["pdfs"] += 1
            s["pdfs with merged tables"] += bool(res["merged"])
            s["merged tables"] += len(res["merged"])
            spans[eng] += [m["pages"][1] - m["pages"][0] + 1 for m in res["merged"]]
            row = index.setdefault((group, doc), {
                "group": group, "pdf": doc, "pdf_path": res["source"], "pdf_abs_path": res["source_pdf"],
                "pdf_pages": scan.get((group, doc), {}).get("document_pages"),
                "pymupdf_tables": None, "docling_tables": None, "pymupdf_merged": None, "docling_merged": None,
                "merged_detail": {}})
            row[f"{eng}_tables"] = len(json.loads((folder / "tables.json").read_text())["tables"])
            row[f"{eng}_merged"] = len(res["merged"])
            row["merged_detail"][eng] = [{"file": m["file"], "pages": m["pages"], "rows": m["rows"]} for m in res["merged"]]

    rows = sorted(index.values(), key=lambda r: (r["group"], r["pdf"]))
    if a.engine == "both" and not a.limit:
        (OUT / "index.json").write_text(json.dumps(rows, indent=1))
        cols = ["group", "pdf", "pdf_path", "pdf_abs_path", "pdf_pages", "pymupdf_tables", "docling_tables", "pymupdf_merged", "docling_merged"]
        with (OUT / "index.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows([[r[c] for c in cols] for r in rows])
    for eng in ENGINES:
        s = stats[eng]
        if s:
            sp = spans[eng]
            print(f"{eng}: {s['pdfs']} PDFs joined, {s['pdfs with merged tables']} with page-spanning tables, "
                  f"{s['merged tables']} merged tables" + (f" (longest {max(sp)} pages, median {sorted(sp)[len(sp) // 2]})" if sp else "")
                  + (f"; {s['no layout.json yet']} PDFs skipped, no layout.json yet" if s["no layout.json yet"] else ""))
    print(f"index: {len(rows)} PDFs -> {OUT / 'index.csv'}" if a.engine == "both" and not a.limit else "")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=[*ENGINES, "both"], default="both")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    postprocess(a.engine, a.limit)


if __name__ == "__main__":
    main()
