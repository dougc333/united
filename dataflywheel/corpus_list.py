"""Every page of the whole corpus that Docling saw a table on, outside batch 2. No model.   -> corpus/list.jsonl"""
import collections as C, json, os, re, sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE, UNITED = Path(__file__).resolve().parent, Path("/Users/dc/united"); MD = UNITED / "table-extraction/colab-md"
batch2 = {l.rstrip("\n").split("\t")[3] for l in open("/Users/dc/plan_united/planning/batch2_kinds.tsv")}
def look(d):
    rel = str(d.relative_to(MD)) + ".pdf"
    if rel in batch2 or not (UNITED / rel).exists(): return rel, None
    return rel, sorted(int(f.name[5:8]) if len(f.name) == 13 else int(re.findall(r"\d+", f.name)[0]) for f in d.glob("page-*.html") if b"<table" in f.read_bytes())
dirs = [Path(a) for a, _, fs in os.walk(MD) if any(f.startswith("page-") for f in fs)]
with ThreadPoolExecutor(16) as pool: got = dict(pool.map(look, dirs))
gone = sum(v is None and r not in batch2 for r, v in got.items()); got = {r: v for r, v in got.items() if v}
(HERE / "corpus/list.jsonl").write_text("".join(json.dumps({"rel": r, "pages": v}) + "\n" for r, v in sorted(got.items())))
kind = lambda r: "drug list" if re.search(r"pdl|drug.?list|formular|preferred-drug|preventive-med|ppaca", r, re.I) else "provider directory" if re.search(r"director", r, re.I) else "handbook" if re.search("handbook|manual", r, re.I) else "other"
c, p = C.Counter(map(kind, got)), C.Counter()
for r, v in got.items(): p[kind(r)] += len(v)
print(len(dirs), "folders;", len(got), "documents,", sum(map(len, got.values())), "table pages outside batch 2; PDF gone:", gone); print(c, p); print("Spanish by name", sum(len(v) for r, v in got.items() if re.search(r"-(ES|SP|SPA)\b|spanish|_ES\b", r)))
