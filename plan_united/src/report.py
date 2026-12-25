"""One page of results from run.db, the audit and the cost log.  python report.py  writes out/report.md"""
import json
import sqlite3
from collections import Counter

from config import OUT, RUN_DB

db = sqlite3.connect(RUN_DB)
one = lambda q: db.execute(q).fetchone()  # noqa: E731
rows = lambda q: db.execute(q).fetchall()  # noqa: E731
docs, pages, usd = one("select count(distinct document), count(*), sum(usd) from pages")
passed = one("select count(*) from pages where status in ('clean','fixed','passed with notes','blank')")[0]
whole = one("select count(*) from (select document from pages group by 1 having sum(status in ('needs a person','error'))=0)")[0]
chunks = Counter(json.loads(l)["kind"] for d, in rows("select distinct document from pages") if (OUT / d / "chunks.jsonl").exists() for l in (OUT / d / "chunks.jsonl").open())
out = [f"# Phase 1 results\n\n{docs:,} documents, {pages:,} pages. {passed:,} pages passed ({100 * passed / pages:.1f}%), {pages - passed:,} are left for a person. "
       f"{whole:,} documents have every page passed. {sum(chunks.values()):,} chunks ({chunks['table']:,} of them tables). AI cost ${usd:.2f}.\n",
       "| Result | Reader that gave it | Pages | AI cost |\n|---|---|---|---|"]
out += [f"| {s} | {r} | {n:,} | ${c:.2f} |" for s, r, n, c in rows("select status, coalesce(reader,''), count(*), coalesce(sum(usd),0) from pages group by 1,2 order by 3 desc")]
out += ["\n## Languages\n", ", ".join(f"{l} {n:,}" for l, n in rows("select coalesce(language,'?'), count(*) from pages group by 1 order by 2 desc"))]
audit = OUT / "audit.jsonl"
if audit.exists():
    a = [json.loads(l) for l in audit.open()]
    bad = [o for o in a if o["serious"]]
    out += [f"\n## Second reading of passed pages by the stronger model\n\n{len(a)} random passed pages, {len(bad)} with a serious error ({100 * len(bad) / max(1, len(a)):.1f}%).\n"]
    out += [f"- {o['document']} page {o['page']}: {o['serious'][0].get('why', '')[:220]}" for o in bad]
out += ["\n## Pages left for a person\n"] + [f"- {d} page {p}: {f or n}" for d, p, f, n in rows("select document,page,coalesce(fail,''),coalesce(note,'') from pages where status in ('needs a person','error') order by 1,2")]
(OUT / "report.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print("\n".join(out[:12]))
