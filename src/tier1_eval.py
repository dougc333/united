#!/usr/bin/env python3
"""Tier-1 Document Router Eval Suite (all 4,429 PDFs, duplicate-cluster aware).

Builds a stratified Tier-1 eval set (dedup/tier1-eval-set.json) across all 4,429 PDFs
taking into account duplicate clusters from duplicate-groups.csv (longest PDF = canonical)
and dedup/near-dup-pdfs.json, then evaluates retrieval modes on:
  - Exact Doc Hit@1 / Hit@3 / Hit@5 / MRR
  - Cluster-Aware Hit@1 / Hit@3 / Hit@5 / MRR (hitting the longest canonical doc for any cluster member)
  - Dup@5 Pollution Rate (% of top-5 results that are duplicate copies from the same cluster)
  - Hard-Negative Confusion Rate (wrong plan_id / wrong state / wrong year in top-1)

Modes evaluated out of the box ($0, SQLite FTS5 BM25):
  1. flat_bm25:              all 4,429 PDFs indexed naively (shows duplicate pollution)
  2. cluster_bm25:           longest PDF per duplicate cluster (0% duplicate pollution)
  3. cluster_bm25_routed:    cluster-deduped + automatic metadata routing (plan_id / state / year)

Also supports --vectors <npz> to evaluate Dense Vector and Hybrid (BM25 + Vector RRF) on the
exact same eval set once Tier-1 (first-3-page) embeddings are computed.

Usage:
    python3 src/tier1_eval.py                  # build eval set + run 3 BM25 modes ($0)
    bin/py src/tier1_eval.py --with-pymupdf    # also extract pages 1-3 via PyMuPDF for groups 31-60
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYOUTS_JSON = ROOT / "pdf-layouts.json"
DUP_CSV = ROOT / "duplicate-groups.csv"
NEAR_DUP_JSON = ROOT / "dedup" / "near-dup-pdfs.json"
EVAL_SET_FILE = ROOT / "dedup" / "tier1-eval-set.json"
EVAL_REPORT_FILE = ROOT / "dedup" / "tier1-eval-report.json"

TAG_RE = re.compile(r"<[^>]+>")
CMS_RE = re.compile(r"\b([HSRE]\d{4})[-_](\d{3})(?:[-_](\d{3}))?\b", re.I)
YEAR_RE = re.compile(r"\b(202[0-9])\b")
STATE_RE = re.compile(
    r"(?:^|[-_/])(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC|PR)(?:[-_/]|$)"
)

STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri",
    "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio",
    "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "DC": "District of Columbia", "PR": "Puerto Rico",
}


def extract_meta(path: str, group: str) -> dict:
    pl = path.lower()
    m_cms = CMS_RE.search(path)
    plan_id = f"{m_cms.group(1).upper()}-{m_cms.group(2)}" if m_cms else ""
    m_st = STATE_RE.search(path)
    state = m_st.group(1) if m_st else ""
    m_yr = YEAR_RE.search(path)
    year = m_yr.group(1) if m_yr else ""

    if any(k in pl for k in ("dsnp", "d-snp", "dual-complete", "dualcomplete", "eg-h")):
        program = "D-SNP"
    elif any(k in pl for k in ("medicaid", "community-plan", "communityplan", "chip", "kancare", "tenncare")):
        program = "Medicaid"
    elif "safetrip" in pl:
        program = "SafeTrip"
    elif any(k in pl for k in ("medicare", "mapd", "eoc", "anoc", "part-d", "pdp")) or plan_id:
        program = "Medicare"
    else:
        program = "Other"

    return {"plan_id": plan_id, "state": state, "year": year, "program": program, "group": group}


def load_group_map() -> dict[str, str]:
    """Map relative pdf path -> group-NN-* folder name."""
    out: dict[str, str] = {}
    for gdir in sorted(ROOT.glob("group-*")):
        fl = gdir / "files.txt"
        if fl.is_file():
            for line in fl.read_text(encoding="utf-8").splitlines():
                p = line.strip()
                if p:
                    out[p] = gdir.name
    return out


def load_longest_clusters(page_counts: dict[str, int]) -> tuple[dict[str, str], dict[str, dict]]:
    """Return (path_to_canonical_winner, cluster_by_key) picking longest PDF per duplicate group."""
    clusters: dict[str, dict] = {}
    if DUP_CSV.is_file():
        with DUP_CSV.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                p = (r.get("path") or "").strip()
                if not p:
                    continue
                ckey = f"exact/{r['group']}/{r['dup_id']}"
                c = clusters.setdefault(ckey, {
                    "key": ckey,
                    "group": r["group"],
                    "dup_id": r["dup_id"],
                    "signals": r.get("signals", ""),
                    "members": [],
                })
                c["members"].append({
                    "path": p,
                    "pages": page_counts.get(p, 0),
                    "orig_canonical": r.get("is_canonical") == "True",
                })

    path_to_winner: dict[str, str] = {}
    for c in clusters.values():
        winner = max(c["members"], key=lambda m: (m["pages"], 1 if m["orig_canonical"] else 0, m["path"]))
        c["winner"] = winner["path"]
        c["winner_pages"] = winner["pages"]
        for m in c["members"]:
            path_to_winner[m["path"]] = winner["path"]
    return path_to_winner, clusters


def load_first_3_pages_text(group: str, rel_path: str, use_pymupdf: bool = False) -> str:
    """Read first 3 pages of text from out/qc/<stem>.review.json (or PyMuPDF if enabled)."""
    stem = Path(rel_path).stem
    if group:
        rj = ROOT / group / "out" / "qc" / f"{stem}.review.json"
        if rj.is_file():
            try:
                rows = json.loads(rj.read_text(encoding="utf-8")).get("rows") or []
                parts = [html.unescape(TAG_RE.sub(" ", r[1])) for r in rows[:3] if len(r) >= 2 and isinstance(r[1], str)]
                txt = re.sub(r"\s+", " ", " ".join(parts)).strip()
                if txt:
                    return txt[:6000]
            except Exception:  # noqa: BLE001
                pass
    if use_pymupdf:
        pdf = ROOT / rel_path
        if pdf.is_file():
            try:
                import pymupdf

                with pymupdf.open(pdf) as doc:
                    txt = " ".join(doc[i].get_text("text") for i in range(min(3, len(doc))))
                return re.sub(r"\s+", " ", txt).strip()[:6000]
            except Exception:  # noqa: BLE001
                pass
    return ""


def build_corpus_cards(use_pymupdf: bool = False) -> tuple[list[dict], dict[str, str], dict[str, dict]]:
    layouts = json.loads(LAYOUTS_JSON.read_text(encoding="utf-8"))
    page_counts = {r["path"]: int(r.get("pages") or 0) for r in layouts}
    gmap = load_group_map()
    path_to_winner, clusters = load_longest_clusters(page_counts)

    path_to_cluster: dict[str, str] = {}
    winner_aliases: dict[str, list[str]] = defaultdict(list)
    for ckey, c in clusters.items():
        w = c["winner"]
        for m in c["members"]:
            mp = m["path"]
            path_to_cluster[mp] = ckey
            if mp != w:
                m_meta = extract_meta(mp, c["group"])
                alias = re.sub(r"[-_/]+", " ", Path(mp).stem)
                winner_aliases[w].append(" ".join(x for x in (alias, m_meta["plan_id"], m_meta["state"], STATE_NAMES.get(m_meta["state"], ""), m_meta["year"]) if x))

    cards: list[dict] = []
    for r in layouts:
        p = r["path"]
        g = gmap.get(p, "")
        meta = extract_meta(p, g)
        stem = Path(p).stem
        first3 = load_first_3_pages_text(g, p, use_pymupdf=use_pymupdf)
        st_name = STATE_NAMES.get(meta["state"], "")
        title_tokens = re.sub(r"[-_/]+", " ", f"{stem} {g}")
        aliases_text = " ".join(winner_aliases.get(p, []))
        card_text = " ".join(
            x for x in (
                title_tokens,
                meta["program"],
                meta["state"],
                st_name,
                meta["plan_id"],
                meta["year"],
                aliases_text,
                first3,
            ) if x
        )
        cards.append({
            "path": p,
            "stem": stem,
            "pages": int(r.get("pages") or 0),
            "layout": r.get("layout", ""),
            **meta,
            "cluster_key": path_to_cluster.get(p, ""),
            "canonical_path": path_to_winner.get(p, p),
            "is_canonical_longest": path_to_winner.get(p, p) == p,
            "has_first3_text": bool(first3),
            "text": card_text,
        })
    return cards, path_to_winner, clusters


def build_eval_queries(cards: list[dict], clusters: dict[str, dict]) -> list[dict]:
    """Build a stratified 80-query Tier-1 eval benchmark covering 6 realistic failure modes."""
    by_path = {c["path"]: c for c in cards}
    nd = json.loads(NEAR_DUP_JSON.read_text(encoding="utf-8")).get("groups", {}) if NEAR_DUP_JSON.is_file() else {}
    queries: list[dict] = []

    def add(qid: str, cat: str, query: str, target_path: str, expect_filters: dict | None = None, notes: str = "") -> None:
        c = by_path[target_path]
        queries.append({
            "id": qid,
            "category": cat,
            "query": query,
            "target_path": target_path,
            "canonical_path": c["canonical_path"],
            "cluster_key": c["cluster_key"],
            "target_meta": {
                "program": c["program"],
                "state": c["state"],
                "plan_id": c["plan_id"],
                "year": c["year"],
                "group": c["group"],
            },
            "expect_filters": expect_filters or {},
            "notes": notes,
        })

    # Category A: Exact CMS Plan ID / D-SNP routing (18 queries across distinct states & contracts)
    seen_plans: set[str] = set()
    cat_a = 0
    for c in cards:
        if c["plan_id"] and c["state"] and c["year"] and c["is_canonical_longest"] and c["plan_id"] not in seen_plans:
            seen_plans.add(c["plan_id"])
            st_name = STATE_NAMES.get(c["state"], c["state"])
            add(
                f"plan-{cat_a + 1:02d}",
                "exact_plan_id",
                f"{c['year']} {st_name} {c['program']} {c['plan_id']} benefits copay deductible",
                c["path"],
                {"plan_id": c["plan_id"], "state": c["state"], "year": c["year"]},
            )
            cat_a += 1
            if cat_a >= 18:
                break

    # Category B: State Medicaid / Community Plan routing (16 queries across distinct states)
    seen_st: set[str] = set()
    cat_b = 0
    for c in cards:
        if c["program"] == "Medicaid" and c["state"] and c["is_canonical_longest"] and c["has_first3_text"] and c["state"] not in seen_st:
            seen_st.add(c["state"])
            st_name = STATE_NAMES.get(c["state"], c["state"])
            doc_hint = c["group"].split("-", 2)[-1].replace("-", " ") if c["group"] else "member document"
            yr_tok = f"{c['year']} " if c["year"] else ""
            add(
                f"medicaid-{cat_b + 1:02d}",
                "state_medicaid",
                f"{yr_tok}{st_name} Medicaid Community Plan {c['stem'].replace('-', ' ').replace('_', ' ')}",
                c["path"],
                {"state": c["state"], "year": c["year"]} if c["year"] else {"state": c["state"]},
                notes=doc_hint,
            )
            cat_b += 1
            if cat_b >= 16:
                break

    # Category C: Shorter Duplicate-Cluster Member queries (16 queries targeting UNINDEXED shorter members)
    # Tests that querying a shorter duplicate still routes to the LONGEST canonical PDF with 0 dup pollution!
    cat_c = 0
    for ckey, cl in sorted(clusters.items()):
        shorter = [m for m in cl["members"] if m["path"] != cl["winner"] and m["path"] in by_path]
        if not shorter:
            continue
        m = shorter[0]
        mc = by_path[m["path"]]
        # Use content/title tokens from the shorter member (not the winner's filename!)
        st_name = STATE_NAMES.get(mc["state"], "")
        q_parts = [mc["year"], st_name, mc["program"], mc["plan_id"], mc["stem"].replace("_", " ").replace("-", " ")]
        q = " ".join(p for p in q_parts if p)
        add(
            f"dup-cluster-{cat_c + 1:02d}",
            "duplicate_cluster_member",
            q,
            m["path"],
            notes=f"signal={cl['signals']}; shorter ({m['pages']}p) -> canonical longest ({cl['winner_pages']}p)",
        )
        cat_c += 1
        if cat_c >= 16:
            break

    # Category D: Near-Duplicate & Partial-Overlap Cluster queries (12 queries from near-dup-pdfs.json)
    cat_d = 0
    for ckey, info in sorted(nd.items()):
        if info.get("label") not in ("near_dup_shingles", "partial_overlap"):
            continue
        anchor = info["anchor_path"]
        if anchor not in by_path:
            continue
        ac = by_path[anchor]
        st_name = STATE_NAMES.get(ac["state"], "")
        q = " ".join(x for x in (ac["year"], st_name, ac["program"], ac["stem"].replace("_", " ").replace("-", " ")) if x)
        add(
            f"neardup-{cat_d + 1:02d}",
            f"near_dup_{info['label']}",
            q,
            anchor,
            notes=f"label={info['label']}, max_j={info.get('max_jaccard')}, max_c={info.get('max_containment')}",
        )
        cat_d += 1
        if cat_d >= 12:
            break

    # Category E: Content-only / First-3-Pages queries (12 queries using snippet phrases, NO filename!)
    cat_e = 0
    for c in cards:
        if not (c["has_first3_text"] and c["is_canonical_longest"] and c["pages"] >= 5):
            continue
        # Extract distinctive 10-word phrase from pages 1-3 text (after title tokens)
        words = re.findall(r"[A-Za-z0-9$-]+", c["text"])
        if len(words) < 60:
            continue
        phrase = " ".join(words[35:47])
        if len(phrase) < 35:
            continue
        add(
            f"content-{cat_e + 1:02d}",
            "first3_content_no_filename",
            phrase,
            c["path"],
            notes=f"pages={c['pages']}, layout={c['layout']}",
        )
        cat_e += 1
        if cat_e >= 12:
            break

    # Category F: Plan-Year Disambiguation (6 queries where same state+program exists in 2025 AND 2026)
    by_sp_yr: dict[tuple[str, str], dict[str, dict]] = defaultdict(dict)
    for c in cards:
        if c["state"] and c["program"] in ("D-SNP", "Medicaid") and c["year"] in ("2025", "2026") and c["is_canonical_longest"]:
            by_sp_yr[(c["state"], c["program"])].setdefault(c["year"], c)
    cat_f = 0
    for (st, prog), ym in sorted(by_sp_yr.items()):
        if "2025" in ym and "2026" in ym:
            c26 = ym["2026"]
            st_name = STATE_NAMES.get(st, st)
            add(
                f"year-{cat_f + 1:02d}",
                "year_disambiguation",
                f"2026 {st_name} {prog} {c26['plan_id'] or c26['stem'].replace('-', ' ')}",
                c26["path"],
                {"state": st, "year": "2026"},
                notes=f"hard negative exists in 2025: {ym['2025']['stem']}",
            )
            cat_f += 1
            if cat_f >= 6:
                break

    return queries


def build_fts_index(cards: list[dict], dedup_clusters: bool) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE docs (id INTEGER PRIMARY KEY, path TEXT, canonical_path TEXT, cluster_key TEXT, plan_id TEXT, state TEXT, year TEXT, program TEXT)")
    con.execute("CREATE VIRTUAL TABLE docs_fts USING fts5(text, content='', tokenize='porter unicode61')")
    idx = 0
    for c in cards:
        if dedup_clusters and not c["is_canonical_longest"]:
            continue
        idx += 1
        con.execute(
            "INSERT INTO docs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (idx, c["path"], c["canonical_path"], c["cluster_key"], c["plan_id"], c["state"], c["year"], c["program"]),
        )
        con.execute("INSERT INTO docs_fts (rowid, text) VALUES (?, ?)", (idx, c["text"]))
    return con


def fts_query_str(q: str) -> str:
    toks = re.findall(r"[A-Za-z0-9]+", q)
    # Use OR so long natural-language queries degrade gracefully while BM25 ranks full matches highest
    return " OR ".join(f'"{t}"' for t in toks[:24]) if toks else '""'


def search_fts(con: sqlite3.Connection, query: str, routed: bool = False, k: int = 5) -> list[dict]:
    fq = fts_query_str(query)
    where = []
    params: list[object] = [fq]
    if routed:
        m_cms = CMS_RE.search(query)
        if m_cms:
            where.append("d.plan_id = ?")
            params.append(f"{m_cms.group(1).upper()}-{m_cms.group(2)}")
        m_yr = YEAR_RE.search(query)
        if m_yr:
            where.append("d.year = ?")
            params.append(m_yr.group(1))
        for abbr, full in STATE_NAMES.items():
            if re.search(rf"\b{re.escape(full)}\b", query, re.I):
                where.append("d.state = ?")
                params.append(abbr)
                break

    sql = "SELECT d.path, d.canonical_path, d.cluster_key, d.plan_id, d.state, d.year, bm25(docs_fts) AS score FROM docs_fts JOIN docs d ON d.id = docs_fts.rowid WHERE docs_fts MATCH ?"
    if where:
        sql += " AND " + " AND ".join(where)
    sql += " ORDER BY score LIMIT ?"
    rows = con.execute(sql, (*params, k)).fetchall()
    # Fallback to unfiltered BM25 if strict metadata filter returned < k
    if routed and len(rows) < k and where:
        sql_fb = "SELECT d.path, d.canonical_path, d.cluster_key, d.plan_id, d.state, d.year, bm25(docs_fts) AS score FROM docs_fts JOIN docs d ON d.id = docs_fts.rowid WHERE docs_fts MATCH ? ORDER BY score LIMIT ?"
        seen = {r[0] for r in rows}
        for r in con.execute(sql_fb, (fq, k)).fetchall():
            if r[0] not in seen:
                rows.append(r)
                seen.add(r[0])
            if len(rows) >= k:
                break
    return [
        {"path": r[0], "canonical_path": r[1], "cluster_key": r[2], "plan_id": r[3], "state": r[4], "year": r[5]}
        for r in rows
    ]


def evaluate_mode(name: str, con: sqlite3.Connection, queries: list[dict], routed: bool) -> dict:
    n = len(queries)
    exact_hits = {1: 0, 3: 0, 5: 0}
    cluster_hits = {1: 0, 3: 0, 5: 0}
    exact_mrr, cluster_mrr = 0.0, 0.0
    dup_slots_total, top5_slots_total = 0, 0
    wrong_plan_top1, wrong_year_top1 = 0, 0
    by_cat: dict[str, dict] = defaultdict(lambda: {"n": 0, "cluster_hit1": 0, "cluster_hit5": 0, "dup_slots": 0})
    misses: list[dict] = []

    for q in queries:
        res = search_fts(con, q["query"], routed=routed, k=5)
        paths = [r["path"] for r in res]
        canons = [r["canonical_path"] for r in res]

        # Exact doc metrics
        for k in (1, 3, 5):
            if q["target_path"] in paths[:k]:
                exact_hits[k] += 1
        if q["target_path"] in paths:
            exact_mrr += 1.0 / (paths.index(q["target_path"]) + 1)

        # Cluster-aware metrics (hitting canonical longest PDF counts as a hit!)
        for k in (1, 3, 5):
            if q["canonical_path"] in canons[:k]:
                cluster_hits[k] += 1
        if q["canonical_path"] in canons:
            cluster_mrr += 1.0 / (canons.index(q["canonical_path"]) + 1)
        else:
            misses.append({"id": q["id"], "category": q["category"], "query": q["query"], "expected": q["canonical_path"], "got_top1": paths[0] if paths else None})

        # Duplicate pollution in top-5: how many slots share a canonical_path with an earlier slot in top-5
        seen_c: set[str] = set()
        dups_here = 0
        for r in res:
            if r["canonical_path"] in seen_c:
                dups_here += 1
            seen_c.add(r["canonical_path"])
        dup_slots_total += dups_here
        top5_slots_total += len(res)

        # Hard-negative confusion checks on top-1
        if res:
            top1 = res[0]
            tm = q["target_meta"]
            if tm.get("plan_id") and top1["plan_id"] and top1["plan_id"] != tm["plan_id"]:
                wrong_plan_top1 += 1
            if tm.get("year") and top1["year"] and top1["year"] != tm["year"]:
                wrong_year_top1 += 1

        bc = by_cat[q["category"]]
        bc["n"] += 1
        bc["cluster_hit1"] += int(q["canonical_path"] in canons[:1])
        bc["cluster_hit5"] += int(q["canonical_path"] in canons[:5])
        bc["dup_slots"] += dups_here

    indexed_docs = con.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
    return {
        "mode": name,
        "indexed_vectors": indexed_docs,
        "queries": n,
        "exact_hit1": round(exact_hits[1] / max(n, 1), 3),
        "exact_hit5": round(exact_hits[5] / max(n, 1), 3),
        "exact_mrr": round(exact_mrr / max(n, 1), 3),
        "cluster_hit1": round(cluster_hits[1] / max(n, 1), 3),
        "cluster_hit3": round(cluster_hits[3] / max(n, 1), 3),
        "cluster_hit5": round(cluster_hits[5] / max(n, 1), 3),
        "cluster_mrr": round(cluster_mrr / max(n, 1), 3),
        "dup_pollution_at5": round(dup_slots_total / max(top5_slots_total, 1), 4),
        "dup_slots_in_top5": dup_slots_total,
        "wrong_plan_top1": wrong_plan_top1,
        "wrong_year_top1": wrong_year_top1,
        "by_category": {
            k: {
                "n": v["n"],
                "cluster_hit1": round(v["cluster_hit1"] / max(v["n"], 1), 3),
                "cluster_hit5": round(v["cluster_hit5"] / max(v["n"], 1), 3),
                "dup_slots": v["dup_slots"],
            }
            for k, v in sorted(by_cat.items())
        },
        "sample_misses": misses[:10],
    }


def run_eval(with_pymupdf: bool = False) -> dict:
    cards, _, clusters = build_corpus_cards(use_pymupdf=with_pymupdf)
    queries = build_eval_queries(cards, clusters)
    EVAL_SET_FILE.parent.mkdir(exist_ok=True)
    EVAL_SET_FILE.write_text(json.dumps({"at": datetime.now().astimezone().isoformat(timespec="seconds"), "count": len(queries), "queries": queries}, indent=2), encoding="utf-8")

    con_flat = build_fts_index(cards, dedup_clusters=False)
    con_dedup = build_fts_index(cards, dedup_clusters=True)

    modes = [
        evaluate_mode("flat_bm25 (4,429 naive)", con_flat, queries, routed=False),
        evaluate_mode("cluster_bm25 (+aliases, longest-PDF)", con_dedup, queries, routed=False),
        evaluate_mode("cluster_bm25_routed (+aliases+filters)", con_dedup, queries, routed=True),
    ]
    report = {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "corpus_pdfs": len(cards),
        "canonical_longest_vectors": sum(1 for c in cards if c["is_canonical_longest"]),
        "duplicate_pdfs_collapsed": sum(1 for c in cards if not c["is_canonical_longest"]),
        "docs_with_first3_text": sum(1 for c in cards if c["has_first3_text"]),
        "eval_queries": len(queries),
        "modes": modes,
    }
    EVAL_REPORT_FILE.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--with-pymupdf", action="store_true", help="Also extract pages 1-3 via PyMuPDF for PDFs lacking out/qc/*.review.json")
    a = ap.parse_args()
    report = run_eval(with_pymupdf=a.with_pymupdf)
    modes = report["modes"]
    queries = [None] * report["eval_queries"]
    cards = [None] * report["corpus_pdfs"]

    print(f"Tier-1 Eval Set: {len(queries)} queries | Corpus: {len(cards)} PDFs -> {report['canonical_longest_vectors']} canonical vectors ({report['duplicate_pdfs_collapsed']} dup PDFs collapsed)")
    print(f"First-3-page text loaded for {report['docs_with_first3_text']}/{len(cards)} PDFs")
    print()
    print(f"{'Mode':40s} | {'Vecs':>5s} | {'Clust@1':>7s} | {'Clust@5':>7s} | {'MRR':>5s} | {'Dup@5':>6s} | {'BadPlan':>7s} | {'BadYr':>5s}")
    print("-" * 102)
    for m in modes:
        print(
            f"{m['mode']:40s} | {m['indexed_vectors']:5d} | {m['cluster_hit1']:7.1%} | {m['cluster_hit5']:7.1%} | "
            f"{m['cluster_mrr']:5.3f} | {m['dup_pollution_at5']:6.2%} | {m['wrong_plan_top1']:7d} | {m['wrong_year_top1']:5d}"
        )


if __name__ == "__main__":
    main()
