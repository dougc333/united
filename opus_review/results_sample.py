"""Draws the 20 pages for the second review, once: a random sample of all finished pages of the 300, pages fixed by code included,
and the same for the 373 benefit and drug pages.

    /Users/dc/geha/.venv/bin/python results_sample.py
"""
import json, random
import server as V

for name, file, seed in (("opus_sample_300.csv", V.SAMPLE20, 20261226), ("opus_benefit.csv", V.SAMPLE373, 20261227)):
    if file.exists(): print(file.name, "is drawn already, it stays as it is"); continue
    all_ = sorted(x["id"] for x in V.results(name, file))
    ids = random.Random(seed).sample(all_, 20)
    V.write(file, json.dumps({"drawn_from": len(all_), "ids": ids}, indent=1))
    print(len(all_), ids)
