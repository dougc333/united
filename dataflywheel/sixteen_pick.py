"""Draws 16 safe pages from kinds of documents that were not among the first 20 checked pages: one page a family.   -> curve/check16.json, then run sixteen.py"""
import json, random
from pathlib import Path
import corpus_count as cc
if __name__ == "__main__":
    NEED = {"drug list": 10, "provider directory": 3, "handbook": 3}; pool = [x for x in cc.placed(cc.rest()) if x["kind"] in NEED]; random.Random(16).shuffle(pool); picks, fam = [], set()
    for k, n in NEED.items():
        for x in pool:
            if x["kind"] == k and x["family"] not in fam and n: fam.add(x["family"]); n -= 1; picks.append(x)
    (Path(__file__).resolve().parent / "curve/check16.json").write_text(json.dumps(picks)); print(len(picks), [(x["kind"], x["rel"][-45:], x["page"]) for x in picks])
