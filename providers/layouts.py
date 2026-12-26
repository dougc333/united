"""Loads the layout specs, specs/*.json: one short file per layout, plus shared.json.

A spec says how to recognize the layout, where its columns are, how names are printed, its labels and symbols, and which fields must be there.
The readers and the checks use the same file. A new layout that works like these mostly needs only a new spec."""
from __future__ import annotations

import json
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "specs"
_all = {f.stem: json.loads(f.read_text()) for f in sorted(FOLDER.glob("*.json"))}
SHARED = _all.pop("shared")
SPECS = {s["layout"]: s for s in _all.values() if "layout" in s}
VARIANTS = [s for s in _all.values() if "variant_of" in s]
COLUMNS = {n: [tuple(c) for c in SPECS[n]["recognize"]["columns"]] for n in SHARED["order"]}


def names(layout: str) -> dict:
    return SPECS.get(layout, {}).get("names", {"style": "bold"})


def required(layout: str) -> list[str]:
    return SPECS.get(layout, {}).get("fields", {}).get("required", ["name", "address", "zip", "phone"])


def whole_document(layout: str) -> str:
    """The layout itself, if a page of it can only be recognized by knowing its document."""
    return layout if SPECS.get(layout, {}).get("recognize", {}).get("for_whole_document") else ""
