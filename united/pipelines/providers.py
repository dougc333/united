"""Category 1: Pure multi-column Provider Directory -> structured SQL rows ($0)."""
from __future__ import annotations

import re

from united.types import PageData, ProviderRow, WordBox

_PHONE_RE = re.compile(r"(?:\+?1[ .\-])?\(?\d{3}\)?[ .\-]\d{3}[ .\-]\d{4}")
_NPI_RE = re.compile(r"\bNPI[\s:#]*(\d{10})\b|\b(\d{10})\b", re.I)
_CSZ_RE = re.compile(r"^\s*([A-Za-z][A-Za-z .'\-]{1,35}),\s*([A-Z]{2})\s+(\d{5}(?:-\d{4})?)\b")
_CRED_RE = re.compile(r",\s*(?:MD|DO|NP|PA|PA-C|DDS|DMD|OD|DPM|DC|RN|APRN|LCSW|PhD|PharmD|FNP|ARNP|CNM|NON)\b", re.I)
_LANG_RE = re.compile(r"^(?:Languages?(?:\s+Spoken)?|Speaks)\s*[:\-]\s*(.*)$", re.I)
_ACCESS_RE = re.compile(r"^(?:[A-Z]{1,3}\s*,\s*)*[A-Z]{1,3}$")
_META_PREFIX_RE = re.compile(
    r"^(?:Group Name|Provider ID|NPI|Ages|Hospital Affiliations|Areas of Expertise|Web address|Cultural Competency|Interpreter|Vendor|Hours|Mo|Tu|We|Th|Fr|Sa|Su|M-)\b",
    re.I,
)


def _split_columns(words: list[WordBox], width: float, height: float) -> list[list[WordBox]]:
    """Detect 3-column (UHC standard), 2-column, or 1-column vertical gutters & trim full-width footers."""
    y_lo, y_hi = height * 0.08, height * 0.94
    body = [w for w in words if y_lo <= 0.5 * (w["y0"] + w["y1"]) <= y_hi]
    if not body:
        return []

    def try_gutters(cuts: list[float]) -> list[list[WordBox]] | None:
        def crosses(w: WordBox) -> bool:
            return any(w["x0"] < g - 2.0 and w["x1"] > g + 4.0 for g in cuts)

        upper = [w for w in body if w["y0"] <= height * 0.78]
        if sum(1 for w in upper if crosses(w)) > 2:
            return None
        footer_cross = [w["y0"] for w in body if w["y0"] > height * 0.78 and crosses(w)]
        y_cut = (min(footer_cross) - 3.0) if footer_cross else y_hi
        trimmed = [w for w in body if w["y0"] <= y_cut]
        bounds = [0.0, *cuts, width + 100.0]
        cols = [
            [w for w in trimmed if bounds[i] <= w["x0"] < bounds[i + 1]]
            for i in range(len(cuts) + 1)
        ]
        return cols if all(len(c) >= 6 for c in cols) else None

    return try_gutters([width * 0.362, width * 0.660]) or try_gutters([width * 0.50]) or [body]


def _column_lines(words: list[WordBox], width: float, height: float) -> list[str]:
    if not words:
        return []
    all_lines: list[str] = []
    for col in _split_columns(words, width, height):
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
    """Extract structured provider directory SQL rows from 1-, 2-, or 3-column page word boxes."""
    lines = _column_lines(page.get("words") or [], float(page.get("width") or 612.0), float(page.get("height") or 792.0))
    rel_path = page.get("rel_path", "")
    page_num = int(page.get("page_num") or 1)
    records: list[ProviderRow] = []

    def flush(block: list[str]) -> None:
        joined = "\n".join(block)
        phone_m = _PHONE_RE.search(joined)
        if not phone_m:
            return
        name = specialty = address = city = state = zip_code = npi = ""
        langs: list[str] = []
        in_lang = False
        prev_was_group = False
        accepting: bool | None = None

        for ln in block:
            if ln.lower().startswith("group name:"):
                prev_was_group = True
                continue
            lang_m = _LANG_RE.match(ln)
            if lang_m:
                in_lang = True
                prev_was_group = False
                if lang_m.group(1).strip():
                    langs.append(lang_m.group(1).strip(" ,.;"))
                continue
            if in_lang:
                if ln.lower().startswith(("provider:", "staff:")):
                    langs.append(ln.split(":", 1)[1].strip(" ,.;"))
                    continue
                in_lang = False

            was_group = prev_was_group
            prev_was_group = False
            if not name and _CRED_RE.search(ln):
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
                npi = npi_m.group(1) or npi_m.group(2) or ""
            low = ln.lower()
            if "accepting existing patients only" in low or "not accepting new patients" in low:
                accepting = False
            elif "accepting new patients" in low:
                accepting = "no" not in low.split()
            elif not name and not _META_PREFIX_RE.match(ln) and not _PHONE_RE.search(ln) and not any(c.isdigit() for c in ln[:3]):
                name = ln
            elif (
                name
                and not specialty
                and not was_group
                and not _ACCESS_RE.match(ln)
                and not _META_PREFIX_RE.match(ln)
                and not ln.lower().startswith((".", "http", "www."))
                and not any(c.isdigit() for c in ln)
                and len(ln) <= 60
            ):
                specialty = ln

        records.append(
            {
                "provider_name": name or block[0],
                "npi": npi,
                "specialty": specialty,
                "phone": phone_m.group(0),
                "address": address,
                "city": city,
                "state": state,
                "zip_code": zip_code,
                "accepting_new": accepting,
                "languages": ", ".join(dict.fromkeys(x for x in langs if x)),
                "rel_path": rel_path,
                "page_num": page_num,
            }
        )

    window: list[str] = []
    for ln in lines:
        has_phone = any(_PHONE_RE.search(x) for x in window)
        if _CRED_RE.search(ln) and has_phone:
            flush(window)
            window = [ln]
        elif ln.lower().startswith(("group name:", "provider id:")) and has_phone and len(window) >= 2:
            # Entity/clinic header (e.g. "Walgreens #6380" or "Mr. Peabody's Optical Shoppe") sits 1 line above
            carry = [window.pop()] if not _PHONE_RE.search(window[-1]) and not _META_PREFIX_RE.match(window[-1]) else []
            flush(window)
            window = carry + [ln]
        else:
            window.append(ln)
    if window:
        flush(window)
    return records
