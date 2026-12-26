"""Which plan each directory belongs to. California commercial plans from the cover page, state plans from the file name and state.

A provider in a directory is in the network of that plan only."""
from __future__ import annotations

import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

from provider_search.data import HOME

FILE = HOME / "plans.json"
COVER = r"SignatureValue(?:TM|™)?(?: (?!HMO|California)[A-Z]\w+){0,4}(?= (?:HMO|California))|SignatureValue|(?:UnitedHealthcare )?(?:Core|Select Plus|Choice Plus|Options|Navigate|Select|Choice|Doctors Plan)\b"
PROGRAMS = [("AHCCCS", "AHCCCS Medicaid"), ("DD-CRS|DD-InNetwork|DD-DV", "AHCCCS Developmental Disabilities"), ("LTC", "Medicaid Long Term Care"), ("CO-CHP", "Child Health Plan Plus"), ("PRIME", "RMHP PRIME"), ("CO-RAE", "RMHP Regional Organization"),
            ("CO-NHP", "NHP Regional Organization"), ("MMA", "Medicaid MMA"), ("IMPlus", "Idaho Medicaid Plus"), ("IN-HCC", "Hoosier Care Connect"), ("PathWays", "PathWays"), ("HealthNet", "MO HealthNet"), ("MS-CAN", "MississippiCAN"),
            ("MS-CHIP", "Mississippi CHIP"), ("Heritage", "Heritage Health Medicaid"), ("(?i:smiles)|NJ-Dental", "NJ Smiles dental for children"), ("NM-", "Turquoise Care"), ("NY-EP", "Essential Plan"), ("Wellness4Me", "Wellness4Me"), ("NY-Medicaid", "Medicaid"),
            ("ECF", "TennCare ECF CHOICES"), ("CHOICES", "TennCare CHOICES"), ("CoverKids", "CoverKids"), ("TN-", "TennCare"), ("TX-(?i:STAR)-Kids", "STAR Kids"), ("TX-(?i:STAR)-Plus", "STAR+PLUS"), ("TX-(?i:STAR)", "STAR"), ("TX-CHIP", "CHIP"),
            ("WA-Provider", "Apple Health"), ("WA-AHE", "Apple Health Expansion"), ("medicaid", "Medicaid")]


def plan_of(path: str, cover: str) -> str:
    """'' if it can't be told."""
    name = path.split("/")[-1]
    if "/ca-pd/" in path:
        m = re.search(COVER, " ".join(cover.split())[:700])
        group = next((f" for {g}" for g in ("CalPERS", "VEBA") if g in " ".join(cover.split())[:300]), "")      # an employer group named on the cover
        return f"California commercial: UnitedHealthcare {m.group().replace('UnitedHealthcare ', '').replace('TM', '').replace('™', '')}{group}" if m else "California commercial, plan name not found"
    state = m.group(1) if (m := re.match(r"([A-Z]{2})[-_]", name)) else "AZ" if name.endswith("AZ.pdf") else ""
    program = next((label for pattern, label in PROGRAMS if re.search(pattern, name)), "")
    return f"{state} state plan,".lstrip() + f" UnitedHealthcare Community Plan" + (f": {program}" if program else "") if state or program else ""


def cover(path: str) -> str:
    return subprocess.run(["pdftotext", "-l", "2", str(HOME.parent / path), "-"], capture_output=True, text=True, timeout=60).stdout


def plans_of(con, record: int) -> str:
    """The plans of all directories that print this entry, not only of the one that is cited."""
    paths = [r[0] for r in con.execute("select distinct path from sources join documents on id=document where record=?", (record,))]
    return "; ".join(sorted({load().get(p, "") for p in paths} - {""}))


def write(paths: list[str]) -> dict[str, str]:
    plans = {p: plan_of(p, cover(p) if "/ca-pd/" in p else "") for p in sorted(paths)}
    FILE.write_text(json.dumps(plans, indent=0))
    load.cache_clear()
    return plans


@lru_cache(maxsize=1)
def load(file: Path = FILE) -> dict[str, str]:
    return json.loads(file.read_text()) if file.exists() else {}
