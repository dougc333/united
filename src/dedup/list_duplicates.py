"""Write one CSV row per PDF that belongs to a duplicate group, from the finished dedup/group-*.json files.

    python src/dedup/list_duplicates.py [out.csv]      # default: duplicate-groups.csv in the project root

Columns: group, dup_id (per group), signals (tables / shingles / both of the whole duplicate group), size, canonical (the copy to keep),
is_canonical, path, member_signals (which signals matched this PDF). Reads whatever groups have finished; rerun when more are done.
"""
import csv
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "duplicate-groups.csv"
    rows, groups, files = 0, 0, sorted(glob.glob(str(ROOT / "dedup" / "group-*.json")))
    with out.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["group", "dup_id", "signals", "size", "canonical", "is_canonical", "path", "member_signals"])
        for f in files:
            d = json.loads(Path(f).read_text())
            for i, g in enumerate(d["groups"], 1):
                groups += 1
                for m in g["members"]:
                    w.writerow([Path(f).stem, i, "+".join(g["signals"]), g["size"], g["canonical"], m["path"] == g["canonical"],
                                m["path"], "+".join(m["signals"])])
                    rows += 1
    print(f"{len(files)} groups with results, {groups} duplicate groups, {rows} PDFs -> {out}")


if __name__ == "__main__":
    main()
