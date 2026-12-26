"""Pure 5-category + ignore page classifier (mirrors CS329Z `pipelines/priority.py`)."""
from __future__ import annotations

from united.types import PageFeatures, RouteResult

VECTOR_BOMB_LIMIT = 1500
PROVIDER_DIR_TOKENS = ("providerdirectory", "findaprovider", "/ca-pd/", "findadentist", "findapharmacy")


def _is_provider_directory(rel_path: str) -> bool:
    low = (rel_path or "").lower()
    if any(tok in low for tok in PROVIDER_DIR_TOKENS):
        return True
    return "directory" in low and ("provider" in low or "pharmacy" in low or "dental" in low or "smiles" in low)


def classify_page(features: PageFeatures) -> RouteResult:
    """Classify a single page from its precomputed PyMuPDF geometry metrics."""
    rel_path = features.get("rel_path", "")
    kind = features.get("kind", "text")
    words = int(features.get("word_count") or 0)
    nums = int(features.get("num_count") or 0)
    widgets = int(features.get("widget_count") or 0)
    imgs = int(features.get("img_count") or 0)
    img_ratio = float(features.get("img_ratio") or 0.0)
    geha_imgs = int(features.get("geha_img_count") or 0)
    cdrawings = int(features.get("cdrawings") or 0)
    is_bomb = int(features.get("is_vector_bomb") or (1 if cdrawings > VECTOR_BOMB_LIMIT else 0))
    n_rect = int(features.get("n_rect") or 0)
    n_hlines = int(features.get("n_hlines") or 0)
    n_curve = int(features.get("n_curve") or 0)
    n_fills = int(features.get("n_fills") or 0)
    draw_frac = float(features.get("draw_frac") or 0.0)
    aligned_rows = int(features.get("aligned_table_rows") or 0)
    col_peaks = int(features.get("col_peaks") or 1)
    form_cue = int(features.get("form_cue") or 0)
    caption_cue = int(features.get("caption_cue") or 0)

    if kind in ("blank", "boilerplate_blank"):
        return {"category": "ignore", "is_blank_form": False, "has_kff_ey_figure": False, "reason": f"blank page ({kind})"}

    is_dir = _is_provider_directory(rel_path)
    is_blank_form = bool(
        widgets >= 2
        or (widgets == 1 and form_cue == 1)
        or (form_cue == 1 and n_rect >= 8 and aligned_rows < 3)
    )
    has_kff_ey = bool(
        not is_dir
        and not is_bomb
        and widgets < 2
        and (
            (caption_cue == 1 and (n_curve >= 20 or geha_imgs >= 1))
            or (geha_imgs >= 1 and words >= 15 and (caption_cue == 1 or nums >= 5))
            or (n_curve >= 50 and n_fills >= 3 and draw_frac >= 0.10 and nums >= 3)
        )
    )

    if is_dir:
        return {
            "category": "provider_directory",
            "is_blank_form": False,
            "has_kff_ey_figure": False,
            "reason": "multi-column provider/pharmacy/dental directory -> SQL table",
        }

    if is_bomb and words < 15 and nums < 3 and imgs == 0:
        return {
            "category": "ignore",
            "is_blank_form": False,
            "has_kff_ey_figure": False,
            "reason": f"decorative vector bomb skipped (cdrawings={cdrawings})",
        }

    if (kind == "image_only" and imgs >= 1) or (words < 15 and (img_ratio >= 0.45 or (imgs >= 1 and not is_bomb))):
        return {
            "category": "raster_scans",
            "is_blank_form": False,
            "has_kff_ey_figure": has_kff_ey,
            "reason": f"raster scan (words={words}, img_ratio={img_ratio:.2f})",
        }

    if is_blank_form:
        return {
            "category": "ignore",
            "is_blank_form": True,
            "has_kff_ey_figure": False,
            "reason": f"blank fillable/flat form skipped (widgets={widgets}, form_cue={form_cue})",
        }

    if words < 25 and nums < 3 and aligned_rows == 0 and not has_kff_ey:
        return {
            "category": "ignore",
            "is_blank_form": False,
            "has_kff_ey_figure": False,
            "reason": "low-text decorative cover page",
        }

    if has_kff_ey:
        return {
            "category": "kff_ey_figures",
            "is_blank_form": False,
            "has_kff_ey_figure": True,
            "reason": f"quantitative chart/figure candidate (curves={n_curve}, imgs={geha_imgs}, caption={caption_cue})",
        }

    if (
        words >= 15
        and aligned_rows == 0
        and n_hlines < 2
        and n_rect < 3
        and n_curve < 10
        and n_fills <= 1
        and geha_imgs == 0
        and caption_cue == 0
    ):
        return {
            "category": "prose",
            "is_blank_form": False,
            "has_kff_ey_figure": False,
            "reason": f"clean {col_peaks}-column prose",
        }

    return {
        "category": "native_tables",
        "is_blank_form": False,
        "has_kff_ey_figure": False,
        "reason": f"table layout (aligned_rows={aligned_rows}, hlines={n_hlines}, rects={n_rect})",
    }
