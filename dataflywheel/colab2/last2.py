"""The last round with the gap in the forced format closed: an empty page, an empty table or an empty row is no longer allowed.   python last2.py WORK OUT MINUTES
Starts from the answers of last.py (folder "last" beside OUT) and asks again only for pages where an empty list came back or may have ended the corrections."""
import json, sys
from pathlib import Path
import last, task


def close(s):
    """Every list needs at least one entry."""
    if isinstance(s, dict):
        if s.get("type") == "array": s["minItems"] = 1
        for v in s.values(): close(v)
    elif isinstance(s, list): [close(v) for v in s]


def keep(r, corrections):
    if "[]" in r["text"] or task.parse(r["text"]) is None and r["end"] == "stop": return False
    said = r.get("said") or []
    return not (corrections and len(said) <= corrections and said and said[-1])  # stopped early with complaints left: the next reply may have been empty


close(last.SCHEMA)
if __name__ == "__main__":
    work, out = Path(sys.argv[1]), Path(sys.argv[2]); old = out.with_name("last"); out.mkdir(parents=True, exist_ok=True)
    if not (old / "last.json").exists() or not json.loads((old / "last.json").read_text()).get("finished"): sys.exit("The last round isn't finished yet. Run its cell first, then this one.")
    for f in sorted(old.glob("w*.jsonl")):
        if (out / f.name).exists(): continue
        r = [json.loads(l) for l in open(f)]; ok = [x for x in r if keep(x, last.VERSIONS[f.name.split("-")[0]][1])]; (out / f.name).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in ok))
        print(f"{f.stem}: {len(r) - len(ok)} of {len(r)} pages are read again", flush=True)
    last.main(work, out, float(sys.argv[3]))
