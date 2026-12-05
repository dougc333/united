#!/usr/bin/env python3
"""Gemini Vision Teacher VLM repair & hybrid Student+Teacher evaluator.

Calls Gemini Vision ONLY on uncertain or failing pages (never the whole corpus), caches
every response in dedup/teacher-cache.json, and enforces a hard --max-usd circuit breaker.

Examples:
    # 1. Benchmark Student (v5) + Gemini Teacher on the 14 failing pages (~$0.05 total)
    GEMINI_API_KEY=... bin/py src/teacher_repair.py --eval-hybrid --only-failures dedup/rsi-eval-v5-iter2.json --max-usd 1.00

    # 2. Benchmark Student (v5) + Gemini Teacher on all uncertainty-routed gold pages
    GEMINI_API_KEY=... bin/py src/teacher_repair.py --eval-hybrid --max-usd 2.00

    # 3. Repair escalated pages from full-corpus dedup/uncertain-pages.json
    GEMINI_API_KEY=... bin/py src/teacher_repair.py --from-uncertain dedup/uncertain-pages.json --max-usd 10.00
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEDUP = ROOT / "dedup"
CACHE_FILE = DEDUP / "teacher-cache.json"
BUDGET_FILE = DEDUP / "rsi-budget.json"
EST_COST_PER_PAGE_USD = 0.004  # conservative estimate for 1 page PNG + short JSON output on Gemini Flash

for _p in (ROOT / "src", ROOT / "src" / "dedup", ROOT / "src" / "table"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

PROMPT = """You are a strict PDF table detector and coordinate repair teacher.
Inspect this PDF page image (any existing purple rectangles are candidate boxes from a fast rule-based detector).

Definition of a TABLE (include ONLY true 2D tables):
- YES: 2+ columns and 2+ rows (or an orphaned table header/continuation at a page break) where row labels pair with column values (benefit schedules, copay grids, drug formularies, fee schedules, aligned key-value tables). Include any footnote printed directly below a table inside its box.
- NO: Tables of Contents (dot leaders / page numbers), charts/bar graphs/infographics, multi-column flowing prose/newsletters, 1-row shaded section banners, bulleted lists without aligned value columns, or blank fillable form lines.

Return JSON ONLY (no markdown prose):
{
  "tables": [
    {
      "box_2d": [ymin, xmin, ymax, xmax],
      "has_footnote": true | false,
      "reason": "<short label>"
    }
  ]
}
Coordinates in box_2d MUST be integers on a 0..1000 scale (0=top/left, 1000=bottom/right). Return {"tables": []} if there are no true tables on this page."""


def load_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(path)


def render_page_png(pdf_rel: str, page_no: int, student_boxes: list[dict], scale: float = 1.5) -> tuple[bytes, float, float]:
    import pymupdf

    with pymupdf.open(ROOT / pdf_rel) as doc:
        pg = doc[page_no - 1]
        w, h = float(pg.rect.width), float(pg.rect.height)
        for b in student_boxes:
            pg.draw_rect(pymupdf.Rect(*b["bbox"]), color=(0.49, 0.13, 0.81), width=2.5)
        png = pg.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png")
    return png, w, h


def parse_teacher_boxes(text: str, page_w: float, page_h: float) -> list[dict]:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return []
    out = []
    for t in data.get("tables") or []:
        b = t.get("box_2d")
        if not (isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) for v in b)):
            continue
        ymin, xmin, ymax, xmax = [max(0.0, min(1000.0, float(v))) for v in b]
        if xmax <= xmin or ymax <= ymin:
            continue
        out.append({
            "bbox": [
                round(xmin / 1000.0 * page_w, 2),
                round(ymin / 1000.0 * page_h, 2),
                round(xmax / 1000.0 * page_w, 2),
                round(ymax / 1000.0 * page_h, 2),
            ],
            "has_footnote": bool(t.get("has_footnote")),
            "reason": str(t.get("reason", ""))[:160],
            "strategy": "teacher_vlm",
        })
    return out


NOUS_BASE = os.environ.get("NOUS_API_BASE", "https://inference-api.nousresearch.com/v1")

TEXT_LAYOUT_PROMPT = """You are a strict PDF table detector and coordinate repair teacher.
You are given the structured text lines and horizontal/vertical rules of one PDF page, with ALL coordinates normalized to 0..1000 (0=top/left, 1000=bottom/right), plus any existing candidate boxes from PyMuPDF.

Definition of a TABLE (include ONLY true 2D tables):
- YES: 2+ columns and 2+ rows (or an orphaned table header/continuation at a page break) where row labels pair with column values (benefit schedules, copay grids, drug formularies, fee schedules, aligned key-value tables). Include any footnote printed directly below a table inside its box.
- NO: Tables of Contents (dot leaders / page numbers), charts/bar graphs/infographics, multi-column flowing prose/newsletters, 1-row shaded section banners, bulleted lists without aligned value columns, or blank fillable form lines.

Return JSON ONLY (no markdown prose):
{
  "tables": [
    {
      "box_2d": [ymin, xmin, ymax, xmax],
      "has_footnote": true | false,
      "reason": "<short label>"
    }
  ]
}
Return {"tables": []} if there are no true tables on this page.

PAGE LAYOUT (normalized 0..1000):
"""


def render_page_layout_text(pdf_rel: str, page_no: int, student_boxes: list[dict]) -> tuple[str, float, float]:
    """Serialize page text lines + wide horizontal rules + candidate boxes on a 0..1000 grid for text-only LLMs (DeepSeek)."""
    import pymupdf

    with pymupdf.open(ROOT / pdf_rel) as doc:
        pg = doc[page_no - 1]
        w, h = float(pg.rect.width), float(pg.rect.height)
        sx, sy = 1000.0 / max(w, 1.0), 1000.0 / max(h, 1.0)
        lines = []
        for b in pg.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            for ln in b["lines"]:
                txt = "".join(s["text"] for s in ln["spans"]).strip()
                if not txt:
                    continue
                x0, y0, x1, y1 = ln["bbox"]
                lines.append((round(y0 * sy), round(x0 * sx), round(y1 * sy), round(x1 * sx), txt[:140]))
        lines.sort()
        hlines = []
        for d in pg.get_drawings():
            r = d.get("rect")
            if r and r.width >= w * 0.40 and r.height <= 4:
                hlines.append(round(r.y0 * sy))
        cand = [
            [round(b["bbox"][1] * sy), round(b["bbox"][0] * sx), round(b["bbox"][3] * sy), round(b["bbox"][2] * sx)]
            for b in student_boxes
        ]
    parts = [f"Candidate boxes [ymin,xmin,ymax,xmax]: {json.dumps(cand)}"]
    if hlines:
        parts.append(f"Wide horizontal lines at y: {sorted(set(hlines))[:40]}")
    parts.append("Text lines [ymin,xmin,ymax,xmax] text:")
    for y0, x0, y1, x1, txt in lines[:180]:
        parts.append(f"[{y0},{x0},{y1},{x1}] {txt}")
    return "\n".join(parts), w, h


def call_nous(
    pdf_rel: str,
    page_no: int,
    student_boxes: list[dict],
    model: str,
    api_key: str,
) -> tuple[str, float, float]:
    """Call Nous Research OpenAI-compatible API (DeepSeek text-layout mode, or vision if model name contains 'vl'/'vision')."""
    import httpx

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    is_vision = any(tok in model.lower() for tok in ("vl", "vision", "pixtral", "llava"))
    if is_vision:
        png, pw, ph = render_page_png(pdf_rel, page_no, student_boxes)
        content: object = [
            {"type": "text", "text": PROMPT},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()}},
        ]
    else:
        layout_txt, pw, ph = render_page_layout_text(pdf_rel, page_no, student_boxes)
        content = TEXT_LAYOUT_PROMPT + layout_txt

    body = {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.0,
        "max_tokens": 800,
    }
    r = httpx.post(f"{NOUS_BASE}/chat/completions", json=body, headers=headers, timeout=180)
    r.raise_for_status()
    msg = (r.json().get("choices") or [{}])[0].get("message") or {}
    return str(msg.get("content") or ""), pw, ph


def call_gemini(png: bytes, model: str, api_key: str) -> str:
    import httpx

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    body = {
        "contents": [{
            "parts": [
                {"text": PROMPT},
                {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(png).decode()}},
            ]
        }],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }
    r = httpx.post(url, json=body, timeout=120)
    r.raise_for_status()
    cands = r.json().get("candidates") or []
    parts = (cands[0].get("content") or {}).get("parts") or [] if cands else []
    return "".join(p.get("text", "") for p in parts)


OPENAI_PROVIDERS = {
    "fireworks": (os.environ.get("FIREWORKS_API_BASE", "https://api.fireworks.ai/inference/v1"), "FIREWORKS_API_KEY", 0.0005),
    "nous": (os.environ.get("NOUS_API_BASE", "https://inference-api.nousresearch.com/v1"), "NOUS_API_KEY", 0.0010),
}


def call_openai_compat(
    base_url: str,
    pdf_rel: str,
    page_no: int,
    student_boxes: list[dict],
    model: str,
    api_key: str,
) -> tuple[str, float, float]:
    """Call Fireworks AI or Nous Research OpenAI-compatible API (vision PNG for multimodal models like DeepSeek V4.1 Flash, text-layout for text-only models)."""
    import httpx

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    is_vision = any(tok in model.lower() for tok in ("vl", "vision", "pixtral", "llava", "deepseek-v4"))
    if is_vision:
        png, pw, ph = render_page_png(pdf_rel, page_no, student_boxes)
        content: object = [
            {"type": "text", "text": PROMPT},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()}},
        ]
    else:
        layout_txt, pw, ph = render_page_layout_text(pdf_rel, page_no, student_boxes)
        content = TEXT_LAYOUT_PROMPT + layout_txt

    body = {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.0,
        "max_tokens": 800,
    }
    r = httpx.post(f"{base_url}/chat/completions", json=body, headers=headers, timeout=180)
    r.raise_for_status()
    msg = (r.json().get("choices") or [{}])[0].get("message") or {}
    return str(msg.get("content") or ""), pw, ph


def resolve_provider(model_spec: str) -> tuple[str, str, str]:
    """Parse 'fireworks:<model>', 'nous:<model>', or 'gemini:<model>' -> (provider, model_id, api_key)."""
    if model_spec.startswith("fireworks:"):
        prov, mid = "fireworks", model_spec.split(":", 1)[1]
    elif model_spec.startswith("nous:"):
        prov, mid = "nous", model_spec.split(":", 1)[1]
    elif model_spec.startswith("gemini:"):
        prov, mid = "gemini", model_spec.split(":", 1)[1]
    elif "fireworks" in model_spec.lower():
        prov, mid = "fireworks", model_spec
    elif "deepseek" in model_spec.lower() or "hermes" in model_spec.lower():
        prov, mid = "nous", model_spec
    else:
        prov, mid = "gemini", model_spec
    if prov in OPENAI_PROVIDERS:
        _, env_var, _ = OPENAI_PROVIDERS[prov]
        key = os.environ.get(env_var, "")
    else:
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    return prov, mid, key


def repair_page(
    pdf_rel: str,
    page_no: int,
    student_boxes: list[dict],
    model: str,
    api_key: str,
    cache: dict,
    budget: dict,
    max_usd: float,
) -> tuple[list[dict], bool]:
    prov, mid, env_key = resolve_provider(model)
    key = api_key or env_key
    ckey = f"{pdf_rel}|{page_no}|{prov}:{mid}"
    if ckey in cache:
        return cache[ckey]["boxes"], True
    cost = OPENAI_PROVIDERS[prov][2] if prov in OPENAI_PROVIDERS else EST_COST_PER_PAGE_USD
    if budget["spent_usd"] + cost > max_usd:
        raise RuntimeError(f"Budget cap reached (${budget['spent_usd']:.3f} >= ${max_usd:.2f})")

    if prov in OPENAI_PROVIDERS:
        base_url = OPENAI_PROVIDERS[prov][0]
        raw, pw, ph = call_openai_compat(base_url, pdf_rel, page_no, student_boxes, mid, key)
    else:
        png, pw, ph = render_page_png(pdf_rel, page_no, student_boxes)
        raw = call_gemini(png, mid, key)

    repaired = parse_teacher_boxes(raw, pw, ph)
    cache[ckey] = {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "boxes": repaired,
        "raw": raw[:800],
    }
    budget["spent_usd"] = round(budget["spent_usd"] + cost, 4)
    budget["calls"] += 1
    save_json(CACHE_FILE, cache)
    save_json(BUDGET_FILE, budget)
    return repaired, False


def eval_hybrid(args: argparse.Namespace) -> None:
    import pymupdf
    import detector_config
    import extract
    import rsi_eval

    prov, mid, api_key = resolve_provider(args.model)
    if not api_key:
        env_name = OPENAI_PROVIDERS[prov][1] if prov in OPENAI_PROVIDERS else "GEMINI_API_KEY"
        raise SystemExit(f"Set {env_name} before running --eval-hybrid with {args.model}")

    seed = {s["id"]: s for s in load_json(DEDUP / "seed-set.json", [])}
    gold = load_json(DEDUP / "gold-boxes.json", {})
    cache = load_json(CACHE_FILE, {})
    budget = load_json(BUDGET_FILE, {"spent_usd": 0.0, "calls": 0})
    only_fail_ids: set[str] | None = None
    if args.only_failures and args.only_failures.exists():
        only_fail_ids = {f["id"] for f in load_json(args.only_failures, {}).get("failures", [])}

    t0 = time.perf_counter()
    results = []
    teacher_used, cache_hits = 0, 0
    for key, rec in sorted(gold.items()):
        if rec.get("status") == "unsure":
            continue
        meta = seed.get(key, {})
        pdf, page = rec["pdf"], int(rec["page"])
        layout, group, split = meta.get("layout", "unknown"), meta.get("group", ""), meta.get("split", "dev")
        gboxes = rec.get("boxes") or []

        pboxes, family = rsi_eval.predict_live(pdf, page, group)
        escalate = False
        if only_fail_ids is not None:
            escalate = key in only_fail_ids
        else:
            with pymupdf.open(ROOT / pdf) as doc:
                pg = doc[page - 1]
                cfg = detector_config.load_config(f"{group}/{pdf}", producer=doc.metadata.get("producer", ""), page_size=(doc[0].rect.width, doc[0].rect.height))
                u = extract.page_uncertainty(pg, pboxes, cfg)
                escalate = u["route"] != "accept"

        if escalate:
            try:
                pboxes, from_cache = repair_page(pdf, page, pboxes, args.model, api_key, cache, budget, args.max_usd)
                teacher_used += 1
                cache_hits += int(from_cache)
            except Exception as e:  # noqa: BLE001
                print(f"  [teacher skipped] {key}: {e}", flush=True)

        m = rsi_eval.match_boxes(pboxes, gboxes, args.iou)
        results.append({"id": key, "pdf": pdf, "page": page, "layout": layout, "split": split, "gold_boxes": len(gboxes), "pred_boxes": len(pboxes), **m})

    by_split = {
        "all": rsi_eval.summarize(results),
        "dev": rsi_eval.summarize([r for r in results if r["split"] == "dev"]),
        "holdout": rsi_eval.summarize([r for r in results if r["split"] == "holdout"]),
    }
    report = {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "mode": f"hybrid_v5+{prov}:{mid}",
        "teacher_pages": teacher_used,
        "cache_hits": cache_hits,
        "est_total_spent_usd": budget["spent_usd"],
        "seconds": round(time.perf_counter() - t0, 2),
        "summary": by_split,
        "failures": [r for r in results if not r["exact_page"]],
    }
    save_json(args.out, report)
    print(f"Hybrid Eval ({report['mode']}, teacher_pages={teacher_used}, cache_hits={cache_hits}, est_spent=${budget['spent_usd']:.3f}) -> {args.out}")
    for name in ("all", "dev", "holdout"):
        s = by_split[name]
        print(f"  {name:8s}: n={s['pages']:3d} | P={s['precision']:.3f} R={s['recall']:.3f} F1={s['f1']:.3f} | mIoU={s['mean_iou']:.3f} | exact={s['exact_page_rate']:.1%} (TP={s['tp']} FP={s['fp']} FN={s['fn']})")


def repair_uncertain_file(args: argparse.Namespace) -> None:
    prov, _, api_key = resolve_provider(args.model)
    if not api_key:
        env_name = OPENAI_PROVIDERS[prov][1] if prov in OPENAI_PROVIDERS else "GEMINI_API_KEY"
        raise SystemExit(f"Set {env_name} before running --from-uncertain with {args.model}")
    data = load_json(args.from_uncertain, {})
    pages = (data.get("escalate_teacher") or []) + (data.get("escalate_docling") or [])
    cache = load_json(CACHE_FILE, {})
    budget = load_json(BUDGET_FILE, {"spent_usd": 0.0, "calls": 0})
    repaired_out = []
    for rec in pages[: args.limit] if args.limit else pages:
        boxes, from_cache = repair_page(rec["pdf"], int(rec["page"]), [], args.model, api_key, cache, budget, args.max_usd)
        repaired_out.append({**rec, "repaired_boxes": boxes, "from_cache": from_cache})
    save_json(args.out, {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "count": len(repaired_out), "items": repaired_out})
    print(f"Repaired {len(repaired_out)} uncertain pages -> {args.out} (est_spent=${budget['spent_usd']:.3f})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="fireworks:accounts/fireworks/models/deepseek-v4p1-flash", help="fireworks:<model> (default), nous:<model>, or gemini:<model>")
    ap.add_argument("--max-usd", type=float, default=5.0, help="Hard dollar circuit-breaker (default: $5.00)")
    ap.add_argument("--iou", type=float, default=0.70)
    ap.add_argument("--eval-hybrid", action="store_true", help="Benchmark Student + Teacher hybrid on 135 gold pages")
    ap.add_argument("--only-failures", type=Path, help="Limit Teacher calls to failing pages from a prior rsi-eval JSON")
    ap.add_argument("--from-uncertain", type=Path, help="Repair escalated pages from dedup/uncertain-pages.json")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out", type=Path, default=DEDUP / "rsi-eval-hybrid.json")
    a = ap.parse_args()
    if a.eval_hybrid:
        eval_hybrid(a)
    elif a.from_uncertain:
        repair_uncertain_file(a)
    else:
        ap.error("Pass --eval-hybrid or --from-uncertain")


if __name__ == "__main__":
    main()
