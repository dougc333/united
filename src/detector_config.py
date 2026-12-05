"""Resolve structural template configs (6 layout classes + family overrides + per-group overrides).

Lookup order (deep-merged, later wins):
    1. configs/templates/<layout>.json
    2. configs/families/<family>.json      (inferred from group / producer / page_size)
    3. <group-dir>/detector_config.json    (optional sparse RSI override)
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / "configs"
TEMPLATES = CONFIGS / "templates"
FAMILIES = CONFIGS / "families"

LAYOUTS = (
    "single-column-text",
    "two-column-text",
    "table-heavy",
    "graphic-heavy",
    "fillable-form",
    "scanned-image-only",
)


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def infer_layout(group_name: str) -> str:
    head = group_name.split("/", 1)[0]
    for layout in LAYOUTS:
        if head.endswith(layout) or layout in head:
            return layout
    return "single-column-text"


def infer_family(
    group_name: str,
    producer: str = "",
    page_size: tuple[float, float] | list[float] | None = None,
) -> str | None:
    """Map a group or PDF structural signature to one of the high-volume RSI family overrides."""
    g = group_name.lower()
    prod = (producer or "").lower()
    w, h = (round(page_size[0]), round(page_size[1])) if page_size else (0, 0)

    if "newsletter" in g or (w, h) == (585, 774):
        return "newsletter-585x774"
    if "evidence-of-coverage" in g or "enrollmentkit" in g or "-ek-" in g or (w, h) == (702, 810):
        return "eoc-702x810"
    if "provider-directory" in g:
        return "provider-dir"
    if "drug-list" in g or "formulary" in g:
        return "formulary-pdl"
    if "pre-sale" in g:
        return "pre-sale-safetrip"
    if "medical-policy" in g:
        return "medical-policy"
    if re.search(r"group-(35|46)-", g):
        return "ey-charts"
    if "forms" in g:
        if "word" in prod:
            return "forms-word"
        if "indesign" in prod:
            return "forms-indesign"
    return None


def load_config(
    group_name: str,
    producer: str = "",
    page_size: tuple[float, float] | list[float] | None = None,
    family: str | None = None,
) -> dict[str, Any]:
    """Load merged detector config for a group/document."""
    group_override_path = ROOT / group_name / "detector_config.json"
    group_override = json.loads(group_override_path.read_text()) if group_override_path.exists() else {}

    layout = group_override.get("extends") or infer_layout(group_name)
    base_path = TEMPLATES / f"{layout}.json"
    cfg = json.loads(base_path.read_text()) if base_path.exists() else {"layout": layout}

    fam = family or group_override.get("family") or infer_family(group_name, producer, page_size)
    if fam:
        fam_path = FAMILIES / f"{fam}.json"
        if fam_path.exists():
            cfg = deep_merge(cfg, json.loads(fam_path.read_text()))
        cfg["family"] = fam

    return deep_merge(cfg, group_override)


def page_triggers(page, cfg: dict[str, Any]) -> dict[str, bool]:
    """Runtime per-page stage triggers (handles mixed pages inside long PDFs)."""
    words = page.get_text("words")
    images = page.get_image_info()
    drawings = len(page.get_cdrawings())
    page_area = max(page.rect.width * page.rect.height, 1.0)
    img_area = sum(
        max(0.0, (i["bbox"][2] - i["bbox"][0]) * (i["bbox"][3] - i["bbox"][1]))
        for i in images
    )
    img_ratio = img_area / page_area
    fig_cfg = cfg.get("figure", {})
    fig_mode = fig_cfg.get("mode", "auto")

    needs_ocr = len(words) < cfg.get("ocr", {}).get("min_words", 5) and bool(images)
    has_figures = (
        fig_mode == "always"
        or (
            fig_mode == "auto"
            and (
                drawings >= fig_cfg.get("min_drawings", 120)
                or img_ratio >= fig_cfg.get("min_image_area_ratio", 0.08)
            )
        )
    )
    has_tables = drawings >= cfg.get("table", {}).get("min_drawings", 8)
    return {
        "needs_ocr": needs_ocr,
        "has_figures": has_figures,
        "has_tables": has_tables,
    }
