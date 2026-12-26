"""Miles between ZIP codes, from the U.S. Census file of ZIP code areas (2025 Gazetteer, public domain).

Straight line between the middles of two areas, so a real drive is longer, and two offices in one ZIP code count as 0 miles apart."""
from __future__ import annotations

import csv
import math
import zipfile
from functools import lru_cache
from pathlib import Path

from provider_search.data import HOME

FILE = HOME / "zips.csv"


def write(census: Path) -> int:
    """zips.csv from 2025_Gaz_zcta_national.zip."""
    with zipfile.ZipFile(census) as z:
        lines = z.read(z.namelist()[0]).decode().splitlines()
    rows = [(r["GEOID"], round(float(r["INTPTLAT"]), 4), round(float(r["INTPTLONG"]), 4)) for r in csv.DictReader(lines, delimiter="|")]
    with open(FILE, "w", newline="") as f:
        csv.writer(f).writerows([("zip", "lat", "lon"), *rows])
    middles.cache_clear()
    return len(rows)


@lru_cache(maxsize=1)
def middles() -> dict[str, tuple[float, float]]:
    with open(FILE) as f:
        return {r["zip"]: (float(r["lat"]), float(r["lon"])) for r in csv.DictReader(f)}


def miles(a: str, b: str) -> float | None:
    """None if the Census has no area for one of them, as for ZIP codes of post office boxes."""
    if a not in middles() or b not in middles():
        return None
    (la, lo), (lb, lp) = [tuple(map(math.radians, middles()[z])) for z in (a, b)]
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((lp - lo) / 2) ** 2
    return 3958.8 * 2 * math.asin(min(1, math.sqrt(h)))


@lru_cache(maxsize=1000)
def within(zip_code: str, radius: float) -> dict[str, float]:
    """ZIP codes whose middle is at most `radius` miles away, with the distance."""
    if zip_code not in middles():
        raise ValueError(f"no distance is known for ZIP code {zip_code!r}")
    return {z: d for z in middles() if (d := miles(zip_code, z)) is not None and d <= radius}
