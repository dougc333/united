"""Category 1: Pure column-aware Provider Directory -> structured SQL rows ($0)."""
from __future__ import annotations

import re

from united.types import PageData, ProviderRow, WordBox

_PHONE_RE = re.compile(r"(?:\+?1[\s.\-]?)?\(?\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4}")
_NPI_RE = re.compile(r"\b(?:NPI[\s:#]*)?(\d{10})\b", re.I)
_CSZ_RE = re.compile(r"^\s*([A-Za-z][A-Za-z .'\-]{1,35}),\s*([A-Z]{2})\s+(\d{5}(?:-\d{4})?)\b")
_CRED_RE = re.compile(r",\s*(?:MD|DO|NP|PA|PA-C|DDS|DMD|OD|DPM|DC|RN|APRN|LCSW|PhD|PharmD)\b", re.I)
_LANG_RE = re.compile(r"(?:Language(?:s)?(?:\s+Spoken)?|Speaks)\s*[:\-]?\s*([A-Za-z, /;]+)", re.I)


def _column_lines(words: list[WordBox], width: float, height: float) -> list[str]:
    """Group words into reading-order lines respecting a 2-column vertical gutter."""
    if not words:
        return []
    y_lo, y_hi = height * 0.06, height * 0.93
    body = [w for w in words if y_lo <= 0.5 * (w["y0"] + w["y1"]) <= y_hi]
    if not body:
        return []

    mid = width * 0.50
    left = [w for w in body if w["x1"] <= mid + 8.0]
    right = [w for w in body if w["x0"] >= mid - 8.0]
    columns = [left, right] if (len(left) >= 10 and len(right) >= 10) else [body]

    all_lines: list[str] = []
    for col in columns:
        col_sorted = sorted(col, key=lambda w: (round(w["y0"] / 3.5), w["x0"]))
        cur_y = -999.0
        cur_words: list[WordBox] = []
        for w in col_sorted:
            if abs(w["y0"] - cur_y) > 3.5:
                if cur_words:
                    cur_words.sort(key=lambda x: x["x0"])
                    all_lines.append(" ".join(x["text"] for x in cur_words).strip())
                cur_words = [w]
                cur_y = w["y0"]
            else:
                cur_words.append(w)
        if cur_words:
            cur_words.sort(key=lambda x: x["x0"])
            all_lines.append(" ".join(x["text"] for x in cur_words).strip())
    return [ln for ln in all_lines if ln]


def extract_providers(page: PageData) -> list[ProviderRow]:
    """Extract structured provider directory records from a single page's word boxes."""
    lines = _column_lines(page.get("words") or [], float(page.get("width") or 612.0), float(page.get("height") or 792.0))
    rel_path = page.get("rel_path", "")
    page_num = int(page.get("page_num") or 1)

    records: list[ProviderRow] = []
    window: list[str] = []

    def flush(block: list[str]) -> None:
        joined = "\n".join(block)
        phone_m = _PHONE_RE.search(joined)
        if not phone_m:
            return
        name = ""
        specialty = ""
        address = ""
        city = state = zip_code = ""
        npi = ""
        languages = ""
        accepting: bool | None = None

        for ln in block:
            if not name and (_CRED_RE.search(ln) or (ln.isupper() and len(ln.split()) >= 2 and not any(c.isdigit() for c in ln))):
                name = ln
                continue
            csz = _CSZ_RE.search(ln)
            if csz and not city:
                city, state, zip_code = csz.group(1).strip(), csz.group(2), csz.group(3)
                continue
            if not address and re.match(r"^\d+\s+[A-Za-z0-9]", ln) and not _PHONE_RE.search(ln):
                address = ln
                continue
            npi_m = _NPI_RE.search(ln)
            if npi_m and not npi:
                npi = npi_m.group(1)
            lang_m = _LANG_RE.search(ln)
            if lang_m and not languages:
                languages = lang_m.group(1).strip(" ,.;")
            low = ln.lower()
            if "accepting new patients" in low:
                accepting = "not accepting" not in low and "no" not in low.split()
            elif not specialty and name and not any(c.isdigit() for c in ln) and len(ln) <= 60:
                specialty = ln

        if not name and block:
            name = block[0]
        records.append(
            {
                "provider_name": name,
                "npi": npi,
                "specialty": specialty,
                "phone": phone_m.group(0),
                "address": address,
                "city": city,
                "state": state,
                "zip_code": zip_code,
                "accepting_new": accepting,
                "languages": languages,
                "rel_path": rel_path,
                "page_num": page_num,
            }
        )

    for ln in lines:
        if _CRED_RE.search(ln) and any(_PHONE_RE.search(x) for x in window):
            flush(window)
            window = [ln]
        else:
            window.append(ln)
            if _PHONE_RE.search(ln) and len(window) >= 3 and any(_CSZ_RE.search(x) for x in window):
                # Look ahead handled naturally on next provider header; cap huge blocks
                if len(window) >= 10:
                    flush(window)
                    window = []
    if window:
        flush(window)
    return records
