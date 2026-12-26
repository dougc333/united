"""Where the provider data is, and small helpers for names, places and numbers. The provider data is only read."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
RUNS = HOME / "runs"
OUT = HOME.parent / "providers/out"
SOURCES = [OUT / "full-all/providers.db", OUT / "extra-full-all/providers.db"]


def read_only(path: Path, any_thread: bool = False) -> sqlite3.Connection:
    """any_thread: for a web server that uses the connection from several threads, one at a time."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=not any_thread)
    con.row_factory = sqlite3.Row
    return con


def version(sources: list[Path]) -> str:
    """A short name for this state of the data: it changes when a source file changes."""
    state = [(str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in sources]
    return hashlib.sha256(json.dumps(state).encode()).hexdigest()[:10]


def index_path(sources: list[Path] = SOURCES) -> Path:
    return RUNS / f"index-{version(sources)}.db"


def plain(text: str) -> str:
    """Lower case, no accents, only letters, digits and single spaces."""
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def digits(text: str) -> str:
    return re.sub(r"\D", "", text or "")


def phones_in(text: str) -> list[str]:
    """10-digit phone numbers, as digits only."""
    return [digits(m) for m in re.findall(r"(?<!\d)\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)", text or "")]


def specialty_key(text: str) -> str:
    """'Family Practice / Medicina Familiar' -> 'family practice'."""
    return plain(re.split(r"\s/\s", text or "")[0])


CREDENTIAL = re.compile(r"^(md|do|np|pa|pac|pa c|dds|dmd|od|dpm|dc|phd|psyd|lcsw|lpc|lmft|mft|rn|aprn|fnp|cnm|cns|crna|pt|ot|slp|aud|ma|ms|msw|bcba|m|f|b|jr|sr|ii|iii|iv)$")


def person(name: str) -> tuple[str, str] | None:
    """'Kim, David C, MD, (M), B' -> ('david', 'kim'). None for a facility or a name that can't be split safely."""
    parts = [p.strip() for p in re.sub(r"\([^)]*\)", "", name or "").split(",")]
    if len(parts) < 3:
        return None
    last, first = plain(parts[0]), plain(parts[1]).split(" ")[0]
    if len(first) < 2 or not last or re.search(r"\d", last + first) or CREDENTIAL.match(first) or len(last.split()) > 2:
        return None
    if not any(CREDENTIAL.match(plain(p)) and len(plain(p)) > 1 for p in parts[2:]):
        return None
    return first, last


def name_key(name: str) -> str:
    p = person(name)
    return " ".join(p) if p else plain(name)


def address_key(address: str, zip_code: str) -> str:
    """Street number and ZIP: the same office is printed with and without 'Ste', 'Street' or a direction."""
    number = re.search(r"\d+", address or "")
    return f"{number.group() if number else plain(address)[:12]}|{(zip_code or '')[:5]}"


def npi_ok(npi: str) -> bool:
    """The check digit every NPI carries."""
    if not re.fullmatch(r"[12]\d{9}", npi or ""):
        return False
    total = 0
    for i, c in enumerate(reversed("80840" + npi)):
        d = int(c) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0
