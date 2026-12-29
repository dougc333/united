# Provider directories

25 December 2026. Everything here ran free on the Mac: no language model and no paid service. Only the table finder of PyMuPDF uses a small layout network, which runs on the Mac.

## 1. Short answer

- **The number:** 359,490 of 452,317 unique pages, 79%, are provider directories, and they sit in just 300 documents.
- **Are they hard to read?** No. Three printed designs hold 99.8% of these pages, and plain code reads them. All 358,728 of those pages are now read.
- **How much is right?** 99.98% of the 4,274,197 printed entries pass every automatic check, with missed ones counted as wrong. Of these, 909 have a phone or NPI that is already printed wrong in the PDF (section 4).
- **How many providers are that?** About 520,000 with an NPI. `provider_records/providers.db` has one record for each (section 8).
- **Should they go into the data flywheel?** No. They repeat a few designs that free code already reads, so the 9B would learn almost nothing it needs.
- **Is there enough data to make the flywheel worth it on the 9B?** Not now. There are 802 varied training pages, against an estimated 5,000 to 20,000 for a fair try. Opus can finish the 1,864 hard pages that are left for about $98 to $196.

## 2. Where the pages are

Unique pages in `rsi/data/corpus.db`, by the route each one was given:

| Route | Pages | Share |
|---|---|---|
| Provider directory (300 documents) | 359,490 | 79.5% |
| Native tables | 66,462 | 14.7% |
| Prose | 16,376 | 3.6% |
| Figures | 9,452 | 2.1% |
| Scans | 537 | 0.1% |
| **All (4,429 files)** | **452,317** | |

The 300 documents by layout:

| Layout | Documents | Pages |
|---|---|---|
| 3 columns, most states | 153 | 256,022 |
| 5 columns, California | 79 | 75,424 |
| 4 columns, North Carolina | 6 | 27,282 |
| Table with lines | 13 | 529 |
| No provider list in it (front matter, guides) | 46 | 184 |
| New Jersey dentists design | 1 | 25 |
| One-off lists, no reader written | 2 | 24 |

## 3. The Temporal workflow

`provider_directories` has these steps:

1. **Group** the documents by layout, from up to 12 pages of each.
2. **Read** 10 pages of each document with the code for its layout. The result is one row per provider and address.
3. **Check** each page against a second, unrelated PDF reader (pdfium): are all printed NPIs, ZIP codes and phone numbers in the rows? Each row must also have its name and address, a valid NPI check digit, and no leftover text.
4. **Merge** rows for the same provider at the same address. Every source document and page is kept.
5. In the mode `all`, **wait for approval** of the layouts, then read, check and merge all their pages.

Rows that fail a check are kept in the table `rows` with the reason, and stay out of the merged list. If a layout is bad, its code gets fixed first. A model would only be considered for what is still left.

Start the server and the worker, each in its own terminal:

```bash
./temporal-server/start.sh
```

```bash
bin/py providers/worker.py
```

Read the sample again:

```bash
bin/py providers/worker.py start --wait
```

Read everything. This does the sample first and prints the workflow id:

```bash
bin/py providers/worker.py start --mode all --run full --wait
```

```bash
bin/py providers/worker.py approve <workflow id> "3 columns" "4 columns" "5 columns"
```

Progress is at http://localhost:8243. Results go to `providers/out/<run>/`: `report.json` has the counts, and `providers.db` has the tables `rows`, `pages`, `providers` and `sources`. A full run writes to `providers/out/full-all/`.

All pages were read twice on 25 December: from 8:16 to 9:30 PM into `providers/out/full-all`, and from 10:11 to 11:20 PM, with the fixes listed in section 4, into `providers/out/v3-all`. **Use `v3-all`** (and `extra-v3` for the pages outside the 300 documents). `full-all` stays as it is, because the answers on the test pages belong to it.

After a fix in the code, this reads only the doubtful pages of a run again:

```bash
bin/py providers/worker.py start --mode repair --run full-all --wait
```

I left the server and one worker running.

## 4. How much is right

### Every page, by the automatic checks

| Layout | Documents | Pages | Providers printed | Read and pass | Missed | Read but fail a check |
|---|---|---|---|---|---|---|
| 3 columns | 153 | 256,022 | 1,741,106 | 1,740,475 (99.96%) | 227 | 404 |
| 5 columns | 79 | 75,424 | 2,440,266 | 2,440,093 (99.99%) | 25 | 148 |
| 4 columns | 6 | 27,282 | 92,825 | 92,769 (99.94%) | 7 | 49 |
| **All** | **238** | **358,728** | **4,274,197** | **4,273,337 (99.98%)** | **259** | **601** |

In the first full read it was 381 missed and 1,844 failing. **909 of the entries that pass have a value that is printed wrong in the PDF**: 537 phones such as "(888) -42-2-79" and 372 NPIs such as 9999999999. They are read as printed and marked in the column `printed_wrong`.

A provider that was printed but not read counts as wrong, and so does every provider on a page where nothing was read.

**Merging** turned the good rows into 1,409,433 records of one provider at one address. 686,101 of them appear in more than one document.

The extra pages outside the 300 documents (2,042 of them were read):

| Layout | Rows | Rows that pass | Missed |
|---|---|---|---|
| New Jersey dentists, 28 documents | 14,065 | 14,064 | 0 |
| Texas pharmacies, 1 document | 3,917 | 3,917 | 0 |
| Tables with lines, 22 documents | 3,146 | 2,916 | 552 phone numbers |
| Other lists, 2 documents | 210 | 210 | 0 |

### A stricter score on fixed pages

`providers/score.py` asks a second, unrelated PDF reader to confirm name, group, provider ID, NPI, address, city, state, ZIP and phone: whole, in order, and with nothing left over between them.

| Pages | First full read | Now |
|---|---|---|
| Practice: 2,150 pages | 28,183 of 28,197 (99.95%) | 28,188 of 28,194 (99.98%) |
| Test: 300 pages | 4,665 of 4,666 | 4,666 of 4,666 |

Both columns cover the same pages. The percentages are weighted by how many providers each layout prints. **On the test pages the two reads are practically equal:** the difference is one New Jersey dentist entry. What the second read improved, mostly county and specialty, is not part of this score.

- **Same pages only.** The scorer stops when a page of the set has no result, and `score.py compare` refuses two results with different pages.
- **Kept apart.** Documents that share many providers, such as one region under three plans, are always in the same set. The test pages were drawn once and are not looked at while fixing.
- **The score was tested too.** I damaged correct entries in 18 ways, such as one wrong digit, a word cut from a name, or the phone number of the next provider. The first version missed several kinds. This one noticed all of them.
- **New Jersey dentists** only have the simpler checks, because their PDFs store the lists in another order.

### What the second read fixed

None of these was noticed by the checks above, except the last two:

| Mistake | Entries changed | Cause |
|---|---|---|
| Wrong county | 82,615 | It was taken from the page head, which names one county, instead of the last black heading before the entry. |
| Specialty broken, cut or missing | 120,537 | Words broken over two lines ("Disea se"), headings cut by the end of a page ("Interna"), and headings on earlier pages that were skipped as duplicates. |
| "Accepting New Patients" lost | 6,595 | A second line, such as "Does Not Accept Male Patients", replaced the first. |
| Codes, web addresses and phones in no field | about 2,000 | Codes without a phone, web addresses without a label, misprinted phones. |
| Entries missed or two names joined | 122 | Pages with a single provider, and names stored with spaces that reach into the column before. |

A new check for the county: in California, North Carolina, New York, Arizona, Texas and Ohio, 31,374 entries had a county that isn't the usual one of their ZIP code. Now it's 3,194, and most of those ZIP codes lie on a county line.

`providers/lost_words.py` compares every printed word of a page with the entries, without any of the reader's own filters. On 800 pages, only page numbers, form numbers and note numbers attached to a name are left over. The lists at the end of the California directories, which only name providers by language or special skill, are not read.

### What is still wrong, by cause

| Cause | Entries |
|---|---|
| Missed | 259 |
| Web address looks odd | 250 |
| Name differs from other entries with the same NPI | 228 |
| Text left over | 82 |
| Other | 41 |

### Limits

- **The test pages.** Claude compared 60 of the 300 test pages with the PDF: no mistake in name, NPI, address, city, state, ZIP or phone in 1,038 entries. That was the first read. The same 60 pages showed the county and specialty mistakes above, so they no longer count as unseen for those fields.
- **Not in the score:** specialty, section, county, languages, hours, web address and codes.
- **Both readers use the text stored in the PDF.** If that differs from what is seen on the page, neither notices.
- **529 pages of tables with lines** in the 300 documents were only read as a sample.
- **There are no unit tests** for this code yet.

## 5. Why these pages don't belong in the data flywheel

`dataflywheel/README.md` says a 9B can work well with more than 10,000 similar pages. The directories do meet that rule, and a 9B could probably learn them. There is still no reason to train on them:

1. **Free code already reads them.** 99.95% of the printed providers pass the checks. The trained 9B still got 42 of 372 test pages wrong (11.3%), on other and harder pages. A model would add cost and new mistakes to a solved job.
2. **359,490 pages are only a few examples.** The flywheel takes at most 25 pages of one layout. Four main designs give about 100 pages. Counting every state as its own layout gives about 700. Counting every state and section gives at most 3,800, and those differ mostly in their headings.
3. **They would drown the useful pages.** Without that limit there would be about 450 directory pages for each of the 802 training pages.
4. **It is the wrong skill.** The 9B is needed for merged cells, footnotes and benefit tables. A directory is a list in columns.

22 directory pages with real tables are already among the 802, which is enough of that kind.

## 6. Is there enough data for the flywheel on the 9B?

**Not now.** The training itself works, but there is too little varied data and too little work left to pay it back.

What works:

| Training pages | Wrong, of 373 dev pages | Wrong, of 372 test pages |
|---|---|---|
| 0 | 199 | 158 |
| 200 | 100 | |
| 400 | 94 | |
| 802 | 68 | 42 |

What is missing:

- **Varied pages.** 50,162 table pages outside batch 2 shrank to 1,226 that are new, safely readable and confirmed by two readers. With batch 2 added and no more than 25 pages per layout, 802 were left. 78% of them are drug lists. The estimate for a fair try is 5,000 to 20,000 varied pages, so there are 6 to 25 times too few. That range is an estimate from other people's projects, not a measurement.
- **Proof on real pages.** The gains are on pages we damaged ourselves. On 100 real hard pages, 31 of the trained 9B's answers pass the code checks. The untrained 27B gets 32.
- **Work to do.** Only 1,864 hard English pages are left. Opus can read them in about three 5-hour windows of the $100 plan, or through the API for about $98 (batch) to $196.

I would look at it again if one of these happens:

- New documents arrive every year, so that the trained model gets used many times.
- There are at least 5,000 varied pages with confirmed answers, from more kinds of tables than drug lists.
- A set of real hard pages checked by hand shows that the 9B is wrong rarely enough.

Opus answers can't fill the gap, because we agreed not to train on Claude output.

Sources: `dataflywheel/9b_dataflywheel.md`, `dataflywheel/curve/result.md`, `dataflywheel/dataflywheel_thousandspages.md`, `/Users/dc/plan_united/cost.md`.

## 7. Review site

**Address:** http://127.0.0.1:8531/ (only this Mac can open it)

Start it if it isn't running:

```bash
/Users/dc/united/bin/py /Users/dc/united/provider_review/server.py
```

It shows a PDF page next to the rows the code read from it, so that a person can say whether they are right. You can review the pages most likely to be wrong, or a random sample of each layout, which gives an error rate. It picks up new results from `providers/out/` by itself.

Your answers are saved at once in `provider_review/reviews/reviews.jsonl`. Nothing is overwritten: the last line for a page counts. More is in `provider_review/README.md`, and `start_page/README.md` lists all the local sites.

## 8. One record per provider

`provider_records/build.py` joins the entries into one record per provider. The entries themselves stay as they are.

| | |
|---|---|
| Entries used | 4,294,444 of 4,295,276 |
| **Providers** | **642,386** |
| With an NPI | 519,860 |
| Without one, mostly in Texas and California | 122,526 |
| People, estimated from the name | 555,022 |
| Offices | 1,344,182 |
| Providers with more than one office | 209,092 |

- **Joining:** by NPI. Entries without one are joined by the plan's own provider ID, or when name, address and phone are all the same. Never by name alone: 71,385 people without an NPI may be the same as another record, and are only listed as such.
- **New patients:** 511,834 entries say yes, 380,657 say no, and 3,401,953 don't say. 66,977 have a limit, such as "Does Not Accept Male Patients".
- **Footnotes:** 13.6 million codes and note numbers now have their meaning. For 20,072 (0.15%) the directory prints none, and they are marked.
- **Checked:** 30 records, the largest ones included, against their entries and against the PDF pages with a second PDF reader. All 30 were right.

```bash
bin/py provider_records/build.py
```

```bash
bin/py provider_records/check.py 30
```

`provider_records/README.md` explains the tables and fields.

## 9. The code

These are copies of the files in `providers/`. The files are what runs. What makes one layout different from another, such as column positions, headings, labels and symbols, is in `providers/specs/*.json`, not in the code.

### workflow.py: the Temporal workflow

```python
"""Temporal workflow `provider_directories`: directory PDFs -> one row per provider and address.

    group by layout -> read sample pages -> check -> merge duplicates          (mode "sample", the default)
    ... -> wait for the signal `approve` -> read all pages -> check -> merge   (mode "all")
    read the doubtful pages of an earlier run again -> check -> merge         (mode "repair", after a fix in the readers)

No step calls a language model or a paid service. In mode "all" nothing beyond the sample is read before a person has sent `approve`
with the layouts that are good enough.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from activities import providers_check, providers_group, providers_layouts, providers_merge, providers_plan, providers_read, providers_repair

QUEUE = "united-providers"
WORKFLOW_NAME = "provider_directories"
PARALLEL = 5                                # documents at a time; leaves half of the Mac's 10 cores free
UNREAD = ("no list", "other list")          # no provider list in it, or a one-off list without a reader


@dataclass
class Params:
    run: str = "sample"                     # folder under providers/out
    mode: str = "sample"                    # "sample", "all" or "repair": after a fix in the code, read the doubtful pages of the run again
    per_doc: int = 10                       # sample pages for each document
    source: str = "directories"             # "directories" or "extra" (extra_pages.csv)
    only: list[str] = field(default_factory=list)   # parts of file names, to try a few documents


@workflow.defn(name=WORKFLOW_NAME)
class ProviderDirectories:
    def __init__(self) -> None:
        self.s: dict = {"phase": "starting", "documents": 0, "done": 0, "pages": 0, "rows": 0, "failures": [], "report": None, "merge": None}
        self.approved: list[str] | None = None
        self.paused = False

    @workflow.query
    def state(self) -> dict:
        return self.s

    @workflow.signal
    def approve(self, layouts: list[str]) -> None:
        """Read all pages of these layouts."""
        self.approved = layouts

    @workflow.signal
    def pause(self) -> None:
        self.paused = True

    @workflow.signal
    def resume(self) -> None:
        self.paused = False

    async def step(self, fn, *args, minutes: int = 30):
        await workflow.wait_condition(lambda: not self.paused)
        return await workflow.execute_activity(fn, args=list(args), start_to_close_timeout=timedelta(minutes=minutes),
                                               heartbeat_timeout=timedelta(minutes=5) if fn in (providers_group, providers_read, providers_repair) else None,
                                               retry_policy=RetryPolicy(maximum_attempts=2))

    async def read_check_merge(self, run: str, groups: list[dict], todo: list[dict], per_doc: int, repair: bool = False) -> None:
        s = self.s
        s.update(phase=("repairing " if repair else "reading ") + run, documents=len(todo), done=0, pages=0, rows=0)
        sem = asyncio.Semaphore(PARALLEL)
        read: list[str] = []

        async def one(g: dict) -> None:
            async with sem:
                try:
                    if repair:
                        r = await self.step(providers_repair, run, g["path"], g["layout"], minutes=120)
                    else:
                        r = await self.step(providers_read, run, g["path"], g["layout"], per_doc, minutes=120)
                    s["pages"] += r["pages"]
                    s["rows"] += r["rows"]
                    read.append(g["path"])
                except Exception as e:  # noqa: BLE001
                    s["failures"].append(f'{g["path"][-60:]}: {str(getattr(e, "cause", None) or e)[:150]}')
                s["done"] += 1

        await asyncio.gather(*(one(g) for g in todo))
        s["phase"] = f"checking {run}"
        s["report"] = await self.step(providers_check, run, groups, sorted(read), minutes=180)
        s["phase"] = f"merging {run}"
        s["merge"] = await self.step(providers_merge, run, minutes=180)

    @workflow.run
    async def run(self, p: Params) -> dict:
        s = self.s
        if p.mode == "repair":
            groups = await self.step(providers_layouts, p.run)
            await self.read_check_merge(p.run, groups, [g for g in groups if g["read"]], 0, repair=True)
            s["phase"] = "done"
            return s
        s["phase"] = "grouping by layout"
        paths = await self.step(providers_plan, p.source, p.only)
        parts = await asyncio.gather(*(self.step(providers_group, paths[i::24]) for i in range(24) if paths[i::24]))
        groups = sorted((g for part in parts for g in part), key=lambda g: -g["pages"])
        readable = [g for g in groups if g["layout"] not in UNREAD]
        await self.read_check_merge(p.run, groups, readable, p.per_doc)
        if p.mode == "all":
            s["phase"] = "waiting for approve"
            await workflow.wait_condition(lambda: self.approved is not None)
            await self.read_check_merge(p.run + "-all", groups, [g for g in readable if g["layout"] in self.approved], 0)
        s["phase"] = "done"
        return s
```

### activities.py: the steps as Temporal activities

```python
"""Temporal activities: thin wrappers around steps.py."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from temporalio import activity

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps  # noqa: E402


def beater():
    last = [0.0]

    def beat(*info):
        if time.time() - last[0] > 5:
            last[0] = time.time()
            activity.heartbeat(*info)
    return beat


@activity.defn
def providers_plan(source: str, only: list[str]) -> list[str]:
    return steps.paths(source, only)


@activity.defn
def providers_group(paths: list[str]) -> list[dict]:
    beat, out = beater(), []
    for p in paths:
        out += steps.group_documents([p])
        beat(p)
    return out


@activity.defn
def providers_read(run: str, path: str, layout: str, per_doc: int) -> dict:
    return steps.read_document(run, path, layout, per_doc, beater())


@activity.defn
def providers_layouts(run: str) -> list[dict]:
    """The layouts found in an earlier run; "read" tells which documents have rows."""
    groups = json.loads((steps.OUT / run / "layouts.json").read_text())
    return [g | {"read": steps.file_of(run, g["path"]).exists()} for g in groups]


@activity.defn
def providers_repair(run: str, path: str, layout: str) -> dict:
    return steps.repair_document(run, path, layout, beater())


@activity.defn
def providers_check(run: str, layouts: list[dict], read: list[str]) -> dict:
    folder = steps.OUT / run
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "layouts.json").write_text(json.dumps(layouts, indent=1))
    return steps.check_run(run, layouts, read)


@activity.defn
def providers_merge(run: str) -> dict:
    return steps.merge_run(run)


ALL = [providers_plan, providers_group, providers_read, providers_layouts, providers_repair, providers_check, providers_merge]
```

### worker.py: worker and starter

```python
"""Worker and starter. Needs the local Temporal server (./temporal-server/start.sh, 127.0.0.1:7243).

    bin/py providers/worker.py                                        run the worker
    bin/py providers/worker.py start --wait                           10 pages of every document
    bin/py providers/worker.py start --mode all --run full            the same, then wait for approve, then all pages
    bin/py providers/worker.py start --mode repair --run full-all     after a fix in the code: the doubtful pages again
    bin/py providers/worker.py approve <workflow id> "3 columns" "4 columns" "5 columns"
"""
from __future__ import annotations

import argparse
import asyncio
import json
import multiprocessing as mp
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio.client import Client  # noqa: E402
from temporalio.worker import SharedStateManager, Worker  # noqa: E402

from activities import ALL  # noqa: E402
from workflow import PARALLEL, QUEUE, WORKFLOW_NAME, Params, ProviderDirectories  # noqa: E402

ADDRESS = "127.0.0.1:7243"


async def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    st = sub.add_parser("start")
    st.add_argument("--run", default="sample")
    st.add_argument("--mode", choices=["sample", "all", "repair"], default="sample")
    st.add_argument("--per-doc", type=int, default=10)
    st.add_argument("--source", choices=["directories", "extra"], default="directories")
    st.add_argument("--only", nargs="*", default=[])
    st.add_argument("--wait", action="store_true")
    ok = sub.add_parser("approve")
    ok.add_argument("id")
    ok.add_argument("layouts", nargs="+")
    a = ap.parse_args()
    client = await Client.connect(ADDRESS)
    if a.cmd == "approve":
        await client.get_workflow_handle(a.id).signal(ProviderDirectories.approve, a.layouts)
    elif a.cmd == "start":
        h = await client.start_workflow(ProviderDirectories.run, Params(a.run, a.mode, a.per_doc, a.source, a.only), id=f"{WORKFLOW_NAME}-{int(time.time())}", task_queue=QUEUE)
        print("started", h.id, flush=True)
        last = ""
        while a.wait:
            s = await h.query(ProviderDirectories.state)
            line = f'{s["phase"]}: {s["done"]}/{s["documents"]} documents, {s["pages"]} pages, {s["rows"]} rows, {len(s["failures"])} failed'
            if line != last:
                print(line, flush=True)
                last = line
            if s["phase"] in ("done", "waiting for approve"):
                print(json.dumps({"failures": s["failures"], "merge": s["merge"]}))
                break
            await asyncio.sleep(2)
    else:
        with ProcessPoolExecutor(PARALLEL) as pool:
            print(f"worker on {QUEUE}", flush=True)
            await Worker(client, task_queue=QUEUE, workflows=[ProviderDirectories], activities=ALL, activity_executor=pool, max_concurrent_activities=PARALLEL,
                         shared_state_manager=SharedStateManager.create_from_multiprocessing(mp.Manager())).run()


if __name__ == "__main__":
    asyncio.run(main())
```

### steps.py: reading, checking and merging

```python
"""The work behind each workflow step, as plain functions. steps 1 to 3 and 5 of the plan. No language model and no paid service;
only PyMuPDF's table finder (grid.py, group.py) uses a small layout network that runs on this computer."""
from __future__ import annotations

import csv
import gzip
import json
import random
import re
import sqlite3
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import groupby
from pathlib import Path

import pymupdf
import pypdfium2 as pdfium

import grid
import group
import layouts as specs
import reader
import records

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "rsi/data/corpus.db"
OUT = Path(__file__).resolve().parent / "out"
SEED = 20261225


# ---------------------------------------------------------------- step 1: documents and layouts
def corpus():
    return sqlite3.connect(f"file:{CORPUS}?mode=ro", uri=True)


@lru_cache(maxsize=1)
def documents() -> dict[str, list[int]]:
    """Path -> its unique pages, for the documents routed as provider directories."""
    docs = defaultdict(list)
    with corpus() as c:
        for path, n in c.execute("select rel_path,page_num from canonical_pages where route_category='provider_directory' order by 1,2"):
            docs[path].append(n)
    for path, pages in extra().items():
        docs.setdefault(path, pages)
    return dict(docs)


@lru_cache(maxsize=1)
def extra() -> dict[str, list[int]]:
    """Provider pages outside those documents: extra_pages.csv, made from the lists of the table work."""
    docs = defaultdict(list)
    with open(Path(__file__).with_name("extra_pages.csv"), newline="") as h:
        for r in csv.DictReader(h):
            docs[r["rel_path"]].append(int(r["page"]))
    return dict(docs)


def paths(source: str, only=()) -> list[str]:
    """source "directories": the documents routed as provider directories. "extra": the provider pages found elsewhere."""
    return [p for p in documents() if (p in extra()) == (source == "extra") and (not only or any(o in p for o in only))]


def group_documents(paths: list[str]) -> list[dict]:
    docs = documents()
    return [group.one(str(ROOT / p), docs[p]) | {"path": p} for p in paths]


# ---------------------------------------------------------------- step 2: read
def file_of(run: str, path: str) -> Path:
    return OUT / run / "rows" / (path.replace("/", "__")[-150:] + ".json.gz")


def printed(pdf, num: int, body, height: float) -> dict[str, Counter]:
    """What a second, unrelated reader (pdfium) finds printed on the page. This is what the rows are checked against."""
    page = pdf[num - 1]
    tp = page.get_textpage()
    if body[3]:
        text = tp.get_text_bounded(left=0, bottom=height - body[3], right=page.get_width(), top=height - body[1])
    else:
        text = tp.get_text_bounded()
    phones = [re.sub(r"\D", "", m.group()) for m in records.PHONE.finditer(text)]
    phones += re.findall(r"Phone:\s*(\d{10})\b", text)
    if not body[3]:
        phones = [re.sub(r"\D", "", p)[-10:] for p in grid.PHONE.findall(text)]
    return {"npi": Counter(re.findall(r"NPI\s*[:#]\s*(\d{10})", text)),
            "zip": Counter(re.findall(r",\s*[A-Z]{2}\s+(\d{5})(?:-?\d{4})?\b", text)), "phone": Counter(phones)}


def printed_ids(pdf, num: int, body, height: float) -> Counter:
    """Provider IDs, found by the second reader."""
    page = pdf[num - 1]
    text = page.get_textpage().get_text_bounded(left=0, bottom=height - body[3], right=page.get_width(), top=height - body[1])
    return Counter(re.findall(r"Provider (?:ID[ \t]*:?|#)[ \t]*([A-Z0-9][A-Z0-9\-]*)[ \t]*[\r\n]", text))


def printed_names(pdf, num: int, degree: str) -> Counter:
    """People printed with a dental degree, found by the second reader anywhere on the page. For lists that have no NPIs."""
    text = pdf[num - 1].get_textpage().get_text_bounded()
    return Counter(plain(m) for m in re.findall(rf"^([^\r\n]*?[A-Za-z]{{2}}[^\r\n]*?), ?(?:{degree})\b", text, re.M))


def plain(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


CONTACT = re.compile(r"TTY|Member Services|Customer Service|Servicios para Miembros|Civil Rights|Nondiscrimination|discrimina", re.I)


def runs_of(nums: list[int]) -> list[tuple[int, int]]:
    out = []
    for n in nums:
        if out and n - out[-1][1] <= 2:
            out[-1] = (out[-1][0], n)
        else:
            out.append((n, n))
    return out


def letters(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.lower())[:15]


def headings_before(doc, layout: str, first: int, known: dict, beat=lambda *_: None) -> dict:
    """The county and specialty that hold where page `first` starts. Their heading can stand many pages earlier, on pages that are left out because
    another directory has the same page. Goes back until both are found, or to the start of the section. known: the headings of the pages seen so far."""
    def page(n):
        if n not in known:
            p, keep = reader.read(doc, n, layout), []
            for l in p.lines:                                # the headings, and one line for everything that stands between two of them
                if l.heading or not keep or keep[-1].heading:
                    keep.append(l)
            p.lines, p.foot = keep, ""
            known[n] = p
            beat(n)
        return known[n]

    section, need, n = letters(page(first).section), {"specialty", "county"}, first - 1
    while need and n >= 1 and page(n).kind in ("list", "other") and (page(n).kind == "other" or not section or letters(page(n).section) in (section, "")):
        need -= {l.heading for l in page(n).lines}
        n -= 1
    head = records.NO_HEADING.copy()
    records.rows_from([page(k) for k in range(n + 1, first)], head)
    return head


def fill_headings(run: str, path: str, layout: str, beat=lambda *_: None) -> dict:
    """For a file read before headings_before existed: the entries of each stretch of pages that stand before its first heading."""
    f = file_of(run, path)
    with gzip.open(f, "rt") as h:
        d = json.load(h)
    doc, known, done = pymupdf.open(str(ROOT / path)), {}, Counter()
    for first, last in runs_of(sorted(c["page"] for c in d["checks"])):
        mine = [r for r in d["rows"] if first <= r["page"] <= last and r["layout"] in specs.COLUMNS and (not r["specialty"] or r.get("county_from") in ("", "page head"))]
        if not mine or first == 1:
            continue
        head = headings_before(doc, layout, first, known, beat)
        for r in mine:
            if not r["specialty"] and head["specialty"]:
                r["specialty"] = head["specialty"]
                done["specialty"] += 1
            if r["county_from"] in ("", "page head") and head["county"]:
                done["county"] += 1
                done["county changed"] += r["county"] != head["county"]
                r["county"], r["county_from"] = head["county"], "heading"
    if done:
        tmp = f.with_suffix(".part")
        with gzip.open(tmp, "wt") as h:
            json.dump(d, h)
        tmp.replace(f)
    return dict(done)


def read_document(run: str, path: str, layout: str, per_doc: int, beat=lambda *_: None, only: list[int] | None = None) -> dict:
    """Read the chosen pages of one document (per_doc 0: all unique pages) and check each page. Writes one file; safe to repeat."""
    pages = only or documents()[path]
    want = pages if not per_doc else sorted(random.Random(f"{SEED}{path}").sample(pages, min(per_doc, len(pages))))
    known = {}
    wanted, rows, checks, feet = set(want), [], [], {"": 0}                   # feet: every different text below the lists, once
    full = str(ROOT / path)
    doc, pdf = pymupdf.open(full), pdfium.PdfDocument(full)
    if layout == "table":
        head, width = grid.find_header(doc)
        for n in want:
            got = grid.read(doc, n, head, width)
            rows += got
            have = printed(pdf, n, (0, 0, 0, 0), 0)["phone"]
            mine = Counter(v for r in got for _, v, _ in r["seen"])
            checks.append({"page": n, "layout": layout, "kind": "list" if have else "other", "rows": len(got), "printed": {"phone": sum(have.values())},
                           "missed": {"phone": sum((have - mine).values())}, "extra": {"phone": sum((mine - have).values())}, "unplaced": 0})
            beat(n)
    else:
        for first, last in runs_of(want):
            start, got, have_read = max(1, first - 1), [], {}
            while True:                                  # step back until the first row on our pages has its name
                nums = range(start, min(len(doc), last + 2) + 1)
                for n in nums:
                    if n not in have_read:
                        have_read[n] = reader.read(doc, n, layout)
                        beat(n)
                stream = [have_read[n] for n in nums]
                got, orphans = records.rows_from(stream, headings_before(doc, layout, start, known, beat) if start > 1 and not per_doc else None)
                named = not any(first <= p <= last for p, _ in orphans)
                if start == 1 or named or first - start >= 64 or stream[0].kind != "list":
                    break
                start = max(1, first - 2 * (first - start) - 1)
            seen = defaultdict(lambda: defaultdict(Counter))
            for r in got:
                for kind, value, page in r["seen"]:
                    seen[page]["zip" if kind == "zip_extra" else kind][value[:5] if kind.startswith("zip") else value] += 1
            for p in stream:
                if p.num not in wanted or not first <= p.num <= last:
                    continue
                mine = [r for r in got if r["page"] == p.num]
                shop = grid.vendors(doc, p.num) if not any(r["npi"] for r in mine) else []
                if len(shop) >= grid.VENDORS["recognize"]["at_least"]:
                    mine, p.layout, p.kind, p.body = shop, "vendors", "list", (0, 0, doc[p.num - 1].rect.width, doc[p.num - 1].rect.height)
                    seen[p.num] = {"phone": Counter(v for r in shop for _, v, _ in r["seen"]), "npi": Counter(), "zip": Counter(), "pid": Counter()}
                    orphans = [(q, t) for q, t in orphans if q != p.num]
                rows += mine
                have = printed(pdf, p.num, p.body, doc[p.num - 1].rect.height) if p.kind != "index" else {k: Counter() for k in ("npi", "zip", "phone")}
                have["pid"] = printed_ids(pdf, p.num, p.body, doc[p.num - 1].rect.height) if p.kind == "list" else Counter()
                got_here = seen[p.num]
                if p.kind == "other" and not have["npi"] and sum(have["zip"].values()) <= 2 and (CONTACT.search(doc[p.num - 1].get_text()) or reader.SAMPLE.search(" ".join(doc[p.num - 1].get_text().split()))):
                    p.kind, have = "contact", {k: Counter() for k in have}          # the plan's own phone numbers, no providers
                degree = specs.SPECS.get(p.layout, {}).get("count_names_by_degree")
                if degree and p.kind == "list":
                    have["name"] = printed_names(pdf, p.num, degree)
                    got_here["name"] = Counter(plain(re.split(rf",? (?:{degree})\b", r["name"])[0]) for r in mine if not r["more_address"] and re.search(rf"\b(?:{degree})\b", r["name"]))
                checks.append({"page": p.num, "layout": p.layout or layout, "kind": p.kind, "rows": len(mine),
                               "printed": {k: sum(v.values()) for k, v in have.items()},
                               "missed": {k: sum((v - got_here[k]).values()) for k, v in have.items()},
                               "extra": {k: sum((got_here[k] - v).values()) for k, v in have.items() if k not in ("pid", "name")},
                               "foot": feet.setdefault(p.foot, len(feet)), "unplaced": sum(1 for r in mine if r["fields"].get("unplaced")),
                               "orphans": [t for q, t in orphans if q == p.num][:5]})
                beat(p.num)
    f = file_of(run, path)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    with gzip.open(tmp, "wt") as h:
        json.dump({"path": path, "layout": layout, "rows": rows, "checks": checks, "feet": list(feet)}, h)
    tmp.replace(f)
    return {"path": path, "pages": len(want), "rows": len(rows)}


def repair_document(run: str, path: str, layout: str, beat=lambda *_: None) -> dict:
    """After a fix in the readers: read again the pages where something was missed or a row failed a check, and the front and back pages.

    The other pages keep their rows. The file is replaced at the end, so a reader of the folder never sees half a document."""
    f = file_of(run, path)
    with gzip.open(f, "rt") as h:
        old = json.load(h)
    pages = documents()[path]
    doubt = {c["page"] for c in old["checks"] if any(c["missed"].values()) or any(LOST_NAME.search(o) for o in c.get("orphans", []))}
    doubt |= {r["page"] for r in old["rows"] if row_problems(r)}
    doubt |= {n for n in pages if n <= 75 or n > pages[-1] - 12}
    again = sorted(n for n in doubt if n in set(pages))
    part = run + ".part"
    read_document(part, path, layout, 0, beat, again)
    with gzip.open(file_of(part, path), "rt") as h:
        new = json.load(h)
    file_of(part, path).unlink()
    redone = set(again)
    by_page = defaultdict(list)
    for r in old["rows"]:
        if r["page"] not in redone:
            by_page[r["page"]].append(r)
    for r in new["rows"]:
        by_page[r["page"]].append(r)
    rows, before = [], None
    for n in sorted(by_page):
        for r in by_page[n]:
            if n in redone and before and not r["specialty"] and before["section"] == r["section"]:      # its heading stands on an earlier page
                r["specialty"] = before["specialty"]
            rows.append(r)
            before = r
    checks = sorted([c for c in old["checks"] if c["page"] not in redone] + new["checks"], key=lambda c: c["page"])
    tmp = f.with_suffix(".tmp")
    with gzip.open(tmp, "wt") as h:
        json.dump({"path": path, "layout": layout, "rows": rows, "checks": checks}, h)
    tmp.replace(f)
    return {"path": path, "pages": len(again), "rows": len(rows)}


# ---------------------------------------------------------------- step 3: check
def luhn(npi: str) -> bool:
    """The check digit every NPI carries (with the fixed prefix 80840)."""
    total = 24
    for i, ch in enumerate(reversed(npi)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


NAME_AND_MORE = re.compile(r"\.{5}|, \((?:M|F|X|U|N|NB)\)(?!,? *B?$)")      # a contents line, or a group behind "(F), B"
LOST_NAME = re.compile(r"\((?:M|F|X|U|N|NB)\)|, (?:MD|DO|NP|PA|DDS|DMD|MA|RN|LCSW)\b")


SECTION_ODD = re.compile(r"\b(?:DDS|DMD|MD|DO|OD|NP)\b|[\u2600-\u27bf\ue000-\uf8ff]|\d{3}-\d{4}")     # a person, a symbol or a phone number in a heading
LABEL_INSIDE = re.compile(r"Provider ID|Provider #|\bNPI\b|Group Name|Phone:|Web address|State License")


def row_problems(r: dict) -> list[str]:
    """What can be seen on the row alone."""
    bad = ["no name"] if not r["name"] else []
    bad += [f"a label inside the {k}" for k in ("name", "group", "address") if LABEL_INSIDE.search(r[k])]
    if SECTION_ODD.search(r["section"]):
        bad.append("a person or symbol inside the section heading")
    if not re.fullmatch(r"[A-Z0-9\-]*", r["provider_id"]) or r["phone"] and not r.get("misprint") and not grid.PHONE.fullmatch(r["phone"]):
        bad.append("odd provider ID or phone")
    bad += [f"odd {k} address" for k in ("web", "email") if odd_web(r["fields"].get(k, ""))]
    if NAME_AND_MORE.search(r["name"]):
        bad.append("more than a name in the name")
    if r.get("extra_city") or r.get("more_npis"):
        bad.append("two providers in one row")
    if len(r["name"]) > 120 or r["fields"].get("unplaced"):
        bad.append("text in no field")
    return bad


def odd_web(v: str) -> bool:
    """A web or email address with a space in it, or without a dot."""
    return v.lower() not in WEB_WORDS and any("." not in w for w in v.split())


WEB_WORDS = {"prefer not to display", "no website address", "no website", "not available", "not available/unknown", "n/a", "none"}


def key_name(n: str) -> set:
    return {w for w in re.findall(r"[a-z]{3,}", n.lower())}


def load(run: str, only: list[str] | None = None):
    """The documents in `only`; without it, every file in the folder."""
    files = sorted((OUT / run / "rows").glob("*.json.gz")) if only is None else sorted(file_of(run, p) for p in only)
    for f in files:
        with gzip.open(f, "rt") as h:
            yield json.load(h)


def norm(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
    short = {"street": "st", "avenue": "ave", "road": "rd", "drive": "dr", "boulevard": "blvd", "suite": "ste", "parkway": "pkwy", "highway": "hwy", "lane": "ln"}
    return " ".join(short.get(w, w) for w in s.split())


def same_provider(r: dict) -> str:
    """Rows with the same key are the same provider at the same address."""
    who = r["npi"] or (r["provider_id"][:9] and "p" + r["provider_id"][:9]) or ""
    return "|".join((who, norm(r["name"].split(" (")[0]), norm(r["address"] or r["phone"]), r["zip"][:5]))


def check_run(run: str, layouts: list[dict], only: list[str] | None = None) -> dict:
    """Judge every row and page; write providers.db and report.json. Returns the report.

    only: the documents read in this run, so that files left by an earlier run with the same name don't count."""
    names, cities = defaultdict(Counter), defaultdict(Counter)
    for d in load(run, only):                     # twice through the files, one document in memory at a time
        for r in d["rows"]:
            if r["npi"]:
                for w in key_name(r["name"]):
                    names[r["npi"]][w] += 1
                names[r["npi"]]["#"] += 1
            if r["zip"]:
                cities[r["zip"][:5]][r["city"].title()] += 1
    db_file = OUT / run / "providers.db"
    db_file.unlink(missing_ok=True)
    db = sqlite3.connect(db_file)
    cols = ("name", "group", "npi", "provider_id", "license", "specialty", "section", "county", "address", "city", "state", "zip", "phone", "codes", "notes",
            "accepting", "more_address", "county_from")
    db.execute("create table rows(id integer primary key, path text, page int, col int, y real, layout text, " + ", ".join(f'"{c}" text' for c in cols) + ", fields text, problems text, printed_wrong text, same text)")
    db.execute("create table pages(path text, page int, layout text, kind text, rows int, printed text, missed text, extra text, problems text, foot int)")
    db.execute("create table feet(path text, foot int, text text)")
    stat = defaultdict(Counter)
    for d in load(run, only):
        S = stat[d["layout"]]
        S["documents"] += 1
        prints_npi = any(c["printed"].get("npi") for c in d["checks"])
        table_cols = {k for r in d["rows"] for k in ("address", "zip") if r[k]} if d["layout"] == "table" else {"address", "zip"}
        page_rows = defaultdict(list)
        page_missed, page_extra = {c["page"]: c["missed"] for c in d["checks"]}, {c["page"]: c["extra"] for c in d["checks"]}
        db.executemany("insert into feet values(?,?,?)", [(d["path"], i, t) for i, t in enumerate(d.get("feet", []))])
        for r in d["rows"]:
            last = r["address"].split()
            for k in (1, 2):                              # "Fuquay / Varina, NC": the city was cut by the line end
                if len(last) > k and not re.search(r"\d", " ".join(last[-k:])):
                    whole = (" ".join(last[-k:]) + " " + r["city"]).title()
                    if cities[r["zip"][:5]].get(whole):
                        r["address"], r["city"] = " ".join(last[:-k]), whole
                        S["city_mended"] += 1
                        break
            # Some providers are printed without NPI, phone or address. That is only an error if the page check says one was missed.
            missed = page_missed.get(r["page"], {})
            bad, must, wrong = row_problems(r), specs.required(r["layout"]), []          # wrong: read as printed, but the PDF itself has an impossible value
            if r.get("misprint"):
                wrong.append(r["misprint"])
            if not r["zip"] and not missed.get("zip"):
                S["printed_without_address"] += 1
            else:
                bad += [f"no {k}" for k in ("address", "zip") if k in must and not r[k] and k in table_cols]
            for k in ("phone", "npi"):
                if not r[k] and (k == "phone" or prints_npi):
                    if missed.get(k) and k in must:             # for national vendors "See website" can stand where the phone would be
                        bad.append(f"no {k}")
                    else:
                        S[f"printed_without_{k}"] += 1
            if r["npi"]:
                if not luhn(r["npi"]):
                    if missed.get("npi") or page_extra.get(r["page"], {}).get("npi"):
                        bad.append("npi fails its check digit")
                    else:                                       # the second reader finds the same number on the page
                        wrong.append("npi")
                seen, words = names[r["npi"]], key_name(r["name"])
                if seen["#"] >= 2 and words and not any(seen[w] > 1 for w in words):
                    bad.append("name differs from other rows with this npi")
                S["npi_seen_again"] += seen["#"] >= 2
            for b in bad:
                S["row: " + b] += 1
            S["rows"] += 1
            S["rows_right"] += not bad
            for w in wrong:
                S["printed_wrong_" + w] += 1
            page_rows[r["page"]].append(bad)
            db.execute(f"insert into rows values(null,?,?,?,?,?,{','.join('?' * len(cols))},?,?,?,?)",
                       (d["path"], r["page"], r["col"], r["y"], r["layout"], *(str(r.get(c, "")) for c in cols), json.dumps(r["fields"], ensure_ascii=False), "; ".join(bad), "; ".join(wrong), same_provider(r)))
        for c in d["checks"]:
            S["pages"] += 1
            S["pages_" + c["kind"]] += 1
            bad = [f"missed {k}" for k, v in c["missed"].items() if v] + [f"extra {k}" for k, v in c["extra"].items() if v]
            only_names = not c["rows"] and not any(c["printed"].values())           # lists by language at the end of the California directories: names, no details
            if c["kind"] == "list" and not only_names and any(LOST_NAME.search(o) for o in c.get("orphans", [])):
                bad.append("a name without its provider")
                S["pages_with_a_lost_name"] += 1
            if any(page_rows[c["page"]]):
                bad.append("a row has a problem")
            m = c["missed"]                               # providers printed on the page but not read, and pages where nothing was read
            lost = max(m.get("npi", 0), m.get("zip", 0)) if c["printed"].get("npi") or c["printed"].get("zip") else m.get("phone", 0)
            S["providers_missed"] += lost
            S["pages_nothing_read"] += bool(lost and not c["rows"])
            if any(c["printed"].values()) or c["rows"]:
                S["pages_with_providers"] += 1
                S["pages_right"] += not bad
            for k, v in c["printed"].items():
                S["printed_" + k] += v
                S["missed_" + k] += c["missed"][k]
                S["extra_" + k] += c["extra"].get(k, 0)
            db.execute("insert into pages values(?,?,?,?,?,?,?,?,?,?)", (d["path"], c["page"], c["layout"], c["kind"], c["rows"], json.dumps(c["printed"]),
                                                                    json.dumps(c["missed"]), json.dumps(c["extra"]), "; ".join(bad), c.get("foot", 0)))
    db.execute("create index i1 on rows(npi)")
    db.execute("create index i2 on rows(same)")
    db.commit()
    db.close()
    total = defaultdict(lambda: [0, 0])
    for g in layouts:
        total[g["layout"]][0] += 1
        total[g["layout"]][1] += g["pages"]
    report = {"run": run, "layouts": {k: {"all_documents": total[k][0], "all_pages": total[k][1], **dict(sorted(stat[k].items()))} for k in sorted(total, key=lambda k: -total[k][1])}}
    (OUT / run / "report.json").write_text(json.dumps(report, indent=1))
    return report


# ---------------------------------------------------------------- step 5: merge
def merge_run(run: str) -> dict:
    """One provider at one address = one record. Every source document and page is kept in `sources`. Rows with a problem stay out."""
    db = sqlite3.connect(OUT / run / "providers.db")
    db.row_factory = sqlite3.Row
    db.executescript("drop table if exists providers; drop table if exists sources; create table providers(id integer primary key, name text, npi text, provider_ids text,"
                     " groups text, specialties text, address text, city text, state text, zip text, phone text, times_printed int, documents int);"
                     "create table sources(provider int, row int, path text, page int)")
    for i, (_, same) in enumerate(groupby(db.execute("select * from rows where problems='' order by same"), key=lambda r: r["same"]), 1):
        rs = list(same)
        most = lambda k: Counter(r[k] for r in rs if r[k]).most_common(1)[0][0] if any(r[k] for r in rs) else ""  # noqa: E731
        many = lambda k: "; ".join(sorted({r[k] for r in rs if r[k]}))  # noqa: E731
        db.execute("insert into providers values(?,?,?,?,?,?,?,?,?,?,?,?,?)", (i, most("name"), most("npi"), many("provider_id"), many("group"), many("specialty"),
                   most("address"), most("city"), most("state"), most("zip"), most("phone"), len(rs), len({r["path"] for r in rs})))
        db.executemany("insert into sources values(?,?,?,?)", [(i, r["id"], r["path"], r["page"]) for r in rs])
    db.commit()
    n = db.execute("select count(*), sum(times_printed), sum(documents>1) from providers").fetchone()
    out = {"rows_in": n[1] or 0, "records": n[0], "in_several_documents": n[2] or 0}
    (OUT / run / "merge.json").write_text(json.dumps(out))
    return out
```

### group.py: which layout a document has

```python
"""Step 1: which layout is each document in? Decided from up to 12 of its pages, by code."""
from __future__ import annotations

import random
import re
from collections import Counter

import pymupdf

import reader
from records import PHONE

ANY_PHONE = re.compile(PHONE.pattern + r"|(?<!\d)[2-9]\d{9}(?!\d)")


def one(path: str, pages: list[int], seed: int = 20261225) -> dict:
    pick = sorted(random.Random(seed).sample(pages, min(12, len(pages))))
    votes, grid, phones, zips, tried = Counter(), 0, 0, 0, 0
    with pymupdf.open(path) as doc:
        for n in pick:
            p = reader.read(doc, n)
            text = doc[n - 1].get_text()
            found = len(ANY_PHONE.findall(text))
            phones += found
            here = len(re.findall(r"\b[A-Z]{2},?\s+\d{5}\b", text))
            zips += here
            if p.layout and (found >= 3 and here >= 3 or p.kind == "index" or re.search(r"NPI|Provider ID|Provider #|Group Name:|Ages:|State License|Languages Spoken", text)):
                votes[p.layout] += 1
            elif found >= 3 and tried < 5:
                tried += 1
                grid += any(t.row_count >= 3 and t.col_count >= 3 for t in doc[n - 1].find_tables().tables)
        size = [round(doc[0].rect.width), round(doc[0].rect.height)]
    if votes and votes.most_common(1)[0][1] >= .2 * len(pick):
        layout = votes.most_common(1)[0][0]
    elif grid and grid >= .5 * tried:
        layout = "table"
    elif phones >= 1.5 * len(pick) and zips >= 1.5 * len(pick):
        layout = "other list"
    else:
        layout = "no list"
    return {"path": path, "pages": len(pages), "layout": layout, "looked_at": len(pick), "size": size, "phones": phones}
```

### reader.py: a page into lines

```python
"""One PDF page -> the lines of its list, in reading order, with the print style that tells names from details.

Three designs make up nearly all directory pages. Each is known by where its columns start on the page: specs/*.json.
Free code only: PyMuPDF, no language model.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

import pymupdf

import layouts

pymupdf.TOOLS.mupdf_display_errors(False)

COLUMNS = layouts.COLUMNS                                 # layout -> places where its columns can start (points from the left edge)
REGION = re.compile(r"^([A-Z][a-z]+(?: [A-Z][a-z]+)?) [-–] (\S.*)$")


@dataclass
class Line:
    page: int
    col: int
    y: float
    text: str
    bold: bool = False
    italic: bool = False
    size: float = 0.0
    gap: bool = False          # empty space above it, or first in its column
    heading: str = ""          # "specialty" (grey box), "county" (black box), "state" (white box)
    notes: str = ""            # raised note numbers, such as 3,8,9
    marks: tuple = ()          # symbols, as the words of the legend


@dataclass
class Page:
    num: int
    layout: str = ""
    kind: str = "other"        # list, index or other
    section: str = ""
    state: str = ""
    county: str = ""
    body: tuple = (0, 0, 0, 0)
    lines: list = field(default_factory=list)
    starts: tuple = ()         # where its columns start
    foot: str = ""             # what is printed below the list: the legend and general notes


def spans(page):
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            if l["dir"][0] < .99:                      # the turned tab at the page edge
                continue
            for s in l["spans"]:
                if s["text"].strip():
                    yield s


def is_bold(s):
    return bool(s["flags"] & 16) or "Bold" in s["font"]


def face(s) -> str:
    return s["font"].lower().replace("-", "")


def best_columns(sp, only: str = ""):
    """The layout whose column starts most of the printed lines keep to; indented lines count for less."""
    base = {}
    for s in sp:
        base.setdefault(round(s["origin"][1]), []).append(s["bbox"])
    # only what starts a line: nothing printed just to its left
    xs = [s["bbox"][0] for s in sp if s["size"] >= 5.5
          and not any(b[0] < s["bbox"][0] - 1 and -3 < s["bbox"][0] - b[2] < 12 for b in base[round(s["origin"][1])])]
    best = ("", (), 0.0, 0.0)
    for name, variants in COLUMNS.items():
        if only and name != only:
            continue
        for starts in variants:
            exact = sum(any(-1.5 <= x - c <= 1.5 for c in starts) for x in xs) / max(1, len(xs))
            near = sum(any(-1.5 <= x - c <= 16 for c in starts) for x in xs) / max(1, len(xs))
            if exact + near > best[2] + best[3]:
                best = (name, starts, exact, near)
    return best


def read(doc, num: int, layout: str = "") -> Page:
    """layout: the design of the whole document. Needed for New Jersey, where a page with one column looks like another design."""
    page = doc[num - 1]
    out = Page(num)
    W, H = page.rect.width, page.rect.height
    draws = page.get_cdrawings()
    rules = sorted(d["rect"][1] for d in draws if d["rect"][2] - d["rect"][0] > W * .7 and d["rect"][3] - d["rect"][1] < 2)
    top = next((y for y in rules if y < H * .2), H * .09)
    for high in (s["no_rule_at_top"] for s in layouts.SPECS.values() if "no_rule_at_top" in s):
        if not any(y < H * .2 for y in rules):            # New Jersey county lists: no rule, and the first names stand right below the title
            start = H * high["list_starts_at"]
            early = [s["bbox"] for s in spans(page) if start < s["bbox"][1] < H * .09 and is_bold(s)]
            if early and all(any(abs(b[0] - c) < 1.5 for c in high["names_at"]) for b in early if b[2] - b[0] > 15):
                top = start
    bottom = next((y for y in rules if y > top + 20), H * .95)
    out.body = (0, top, W, bottom)
    sp = [s for s in spans(page) if s["size"] >= 4 and s["bbox"][0] < W * .92]
    head = [s for s in sp if s["bbox"][3] <= top + 1]
    body = [s for s in sp if top - 1 < (s["bbox"][1] + s["bbox"][3]) / 2 < bottom]
    for s in head:
        t = s["text"].strip()
        m = REGION.match(t)
        if m:
            out.state, out.county = m.groups()
        elif not t.isdigit():
            out.section = (out.section + " " + t).strip()
    all_text = " ".join(s["text"] for s in spans(page) if s["bbox"][1] < top)
    leaders = sum(bool(re.search(r"\.{4,}\s*\d*|\w\s*,?\s*\d+(, \d+)+$", s["text"])) for s in body)     # "Chapman, Lindsay G, NP ..... 2907"
    name, starts, exact, near = best_columns(body, layouts.whole_document(layout))
    if leaders >= 15 and leaders > .2 * len(body) or sum(bool(re.search(r"\.{25,}\s*\d+", s["text"])) for s in body) >= 3:      # or a table of contents
        out.layout, out.kind = name, "index"
        return out
    want = layouts.SPECS[name]["recognize"] if name else {"exact": 1, "near": 1}
    if not (exact >= want["exact"] and near >= want["near"]) \
            or sum(bool(re.match(r"1-\d{3}-\d{3}-\d{4}$", s["text"].strip())) for s in body) >= 4:          # Tennessee prints 1-800-805-6989
        starts, few = front_columns(body), few_entries(body, layout)
        if few and not (starts and len(starts) > 1):
            name, starts = layout, few
        elif not starts:
            return out
        else:
            name, top = "front list", 0
            body = [s for s in sp if s["bbox"][3] < H * .95]
            out.body = (0, 0, W, H * .95)
            out.section = " ".join(s["text"].strip() for s in body if s["size"] >= 14 and is_bold(s) and "UHCC" not in s["text"])
            body = [s for s in body if s["size"] < 14]
    out.layout, out.starts = name, starts
    if re.search(r"\bIndex\b", all_text):
        out.kind = "index"
        return out
    out.kind = "list"
    if out.body[3] < H * .95:
        out.foot = foot_text(sp, bottom)
    body = [s for s in body if not NOT_ENTRIES.search(s["text"])]

    boxes, box_of = [], layouts.SHARED["headings"]
    for d in draws:
        r, f = d["rect"], d.get("fill")
        if f and 60 < r[2] - r[0] < 260 and 12 < r[3] - r[1] < 120:
            if min(f) > .97 and d["type"] != "fs":            # a white box counts only with a drawn edge
                continue
            boxes.append((r, box_of["black box" if max(f) < .25 else "white box" if min(f) > .97 else "grey box"]))
    spec = layouts.SPECS[name]
    variant = next((v for v in layouts.VARIANTS if v["variant_of"] == name and any(v["recognize"]["font"] in face(s) and s["text"].strip()[:1] in v["recognize"]["signs"] for s in body)), None)
    pictures = []                                           # there the wheelchair and the clock are small pictures, told apart by their width
    for b in (page.get_image_info() if variant else []):
        x0, y0, x1, y1 = b["bbox"]
        means = next((p["means"] for p in variant["pictures"] if abs(y1 - y0 - p["height"]) < .3 and abs(x1 - x0 - p["width"]) < .3), "")
        if means:
            pictures.append((x0, (y0 + y1) / 2, means))
    cols = [[] for _ in starts]
    for s in body:
        x = s["bbox"][0] + .22 * s["size"] * (len(s["text"]) - len(s["text"].lstrip()))       # some names are stored with spaces in front, which reach into the column before
        cols[max((i for i, c in enumerate(starts) if x >= c - 4), default=0)].append(s)
    for ci, col in enumerate(cols):
        rows: list[list] = []
        for s in sorted((s for s in col if s["size"] >= 5.5), key=lambda s: (s["origin"][1], s["bbox"][0])):
            if rows and abs(rows[-1][0]["origin"][1] - s["origin"][1]) <= 2.5:
                rows[-1].append(s)
            else:
                rows.append([s])
        small = [s for s in col if s["size"] < 5.5]
        prev = None
        for r in rows:
            r.sort(key=lambda s: s["bbox"][0])
            y0, y1 = min(s["bbox"][1] for s in r), max(s["bbox"][3] for s in r)
            mid, xm = (y0 + y1) / 2, (r[0]["bbox"][0] + r[-1]["bbox"][2]) / 2
            kind = next((k for b, k in reversed(boxes) if b[0] - 3 <= xm <= b[2] + 3 and b[1] - 2 <= mid <= b[3] + 2), "")
            notes = ",".join(s["text"].strip(" ,") for s in small if y0 - 2 <= (s["bbox"][1] + s["bbox"][3]) / 2 <= y1)
            marks = tuple(m["means"] for m in spec.get("symbols", ()) if any(m["sign"] in s["text"] and m["font"] in face(s) for s in r))
            words = [s["text"] for s in r]
            if variant:
                left, right = starts[ci] - 4, starts[ci + 1] - 4 if ci + 1 < len(starts) else W
                marks = tuple(w for x, y, w in pictures if left <= x < right and y0 - 1 <= y <= y1 + 1)
                for k, s in enumerate(r):
                    for m in variant["symbols"]:
                        if m["font"] not in face(s):
                            continue
                        alone = rf"(?:^|\s){m['sign']}(?=\s|$)"
                        marks += (m["means"],) * bool(re.search(alone if m.get("stands_alone") else m["sign"], s["text"]))
                        words[k] = re.sub(alone, "", words[k]) if m.get("stands_alone") else ""
            text = re.sub(r"\s+", " ", " ".join(words)).replace(" ,", ",").strip()
            for find, put in spec.get("clean", ()):
                text = re.sub(find, put, text).strip()
            step = r[0]["origin"][1] - prev if prev is not None else 999
            size = r[0]["size"]
            out.lines.append(Line(num, ci, round(y0, 1), text, is_bold(r[0]), "Ital" in r[0]["font"] or bool(r[0]["flags"] & 2),
                                  size, step > size * 1.55, kind, notes, marks))
            prev = r[0]["origin"][1]
    if name == "front list":                                  # "Beatrice, NE" stands over its clinics; the page number is no name
        out.lines = [l for l in out.lines if not re.fullmatch(r"\d+", l.text)]
        for l in out.lines:
            if re.fullmatch(r"(?:\d+ )?[A-Z][A-Za-z.' \-]+, [A-Z]{2}", l.text) and l.bold:
                l.heading, l.text = "county", re.sub(r"^\d+ ", "", l.text)
    if spec["names"]["style"] == "above provider ID":
        mark_names(out.lines)
    return out


CITY_LINE = re.compile(r"^[A-Z][A-Za-z.' \-]+, ?[A-Z]{2},? +\d{5}")
SAMPLE = re.compile(layouts.SHARED["sample_pages"])
NOT_ENTRIES = re.compile("|".join(layouts.SHARED["not_entries"]))


def few_entries(sp, layout: str) -> tuple:
    """A page of a known document with only one or two providers on it: too few lines to vote on the columns, but every NPI or city line keeps to them."""
    sure = [s["bbox"][0] for s in sp if re.match(r"NPI\s*:\s*\d", s["text"].strip()) or CITY_LINE.match(s["text"].strip())]
    if not sure or layout not in COLUMNS or SAMPLE.search(" ".join(s["text"] for s in sp)):
        return ()
    return next((c for c in COLUMNS[layout] if all(any(abs(x - k) <= 1.5 for k in c) for x in sure)), ())


def foot_text(sp, bottom: float) -> str:
    """The legend as printed; a raised note number is written as {3}."""
    low = [s for s in sp if s["bbox"][1] > bottom - 2]
    end = max((s["bbox"][1] for s in low if not s["text"].strip().isdigit()), default=0)                   # the page number stands alone below
    low = [s for s in low if not (s["text"].strip().isdigit() and s["bbox"][1] > end + 4)]
    parts = ["{%s}" % s["text"].strip() if s["size"] < 7 and s["text"].strip().isdigit() else s["text"].strip() for s in low]
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def front_columns(sp) -> tuple:
    """Clinic lists at the front of some directories, without NPIs: bold name, address, city line, phone. Their columns stand where the city lines start."""
    want = layouts.SPECS["front list"]["recognize"]
    text = " ".join(s["text"] for s in sp)
    if re.search(rf"\b{want['never_says']}\b", text):
        return ()
    x = Counter(round(s["bbox"][0]) for s in sp if re.match(r"^[A-Z][A-Za-z.' \-]+, ?[A-Z]{2},? +\d{5}", s["text"].strip()))
    x = [k for k, n in sorted(x.items()) if n >= want["city_lines_per_column"]]
    starts = tuple(k for i, k in enumerate(x) if not i or k - x[i - 1] > 60)
    names = sum(is_bold(s) and any(abs(s["bbox"][0] - k) < 3 for k in starts) for s in sp)
    return starts if starts and names >= want["bold_names"] else ()


def mark_names(lines):
    """There the names are not printed bold: a name is the capital lines between the details of one provider and the next "Provider ID"."""
    def plain(k, col):
        l = lines[k]
        return l.col == col and not l.heading and l.text == l.text.upper() and not re.search(r":|\d{3}-\d{4}|, [A-Z]{2} \d{5}", l.text)

    for i, l in enumerate(lines):
        last = i + 1 == len(lines) or lines[i + 1].col != l.col
        if l.text.startswith("Provider ID"):
            l.bold, k = True, i - 1
        elif last and plain(i, l.col):                         # the ID follows in the next column
            k = i
        else:
            continue
        back = k
        while back >= 0 and back > k - 5 and plain(back, l.col):
            back -= 1
        if l.bold or back >= 0 and lines[back].col == l.col and (lines[back].heading or re.match(r"Ages|Accepting|Not ", lines[back].text)):
            for b in lines[back + 1:k + 1]:
                b.bold = True
```

### layouts.py: loads the layout specs

```python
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
```

### records.py: lines into providers

```python
"""Lines in reading order -> one row per provider and address. A state machine, no language model.

A row is born at a name: a bold line in the 3 and 4 column designs, an 8 point line in the 5 column design.
A further address printed under the same name makes a further row with the same name and NPI.
Lines flow on from column to column and from page to page, so a provider cut by a page end stays whole.
"""
from __future__ import annotations

import re

import layouts

MISPRINT = re.compile(r"^(?:\(\d{3}\)\s*[\d\- ]{4,10}\d|\d{8,9})(?=\s*,|\s*$)")          # phones printed wrong in the PDF: "(888) -42-2-79", "316339007"
PHONE = re.compile(r"\(?\b\d{3}(?:\)|\)?[ .\-]\s?)\d{3}[ .\-]\d{4}\b")
CSZ = re.compile(r"^(.*?),?\s+([A-Z]{2})\s+(\d{5}(?:-?\d{4})?)$")
CITY = re.compile(r"^[A-Z][A-Za-z.' \-]+, [A-Z]{2} \d{5}")
NPI = re.compile(r"^NPI\s*[:#]\s*(\d{7,10})?$")                                   # some are printed with 8 digits; the check digit test reports them
PID = re.compile(r"^Provider (?:ID\s*:?|#)\s*([A-Z0-9][A-Z0-9\-]*)?$")            # 008007197001, WILL25-7, 001180023AAY
CODES = re.compile(r"^[,\s]*([A-Z]{1,3}|\d{1,2})(\s*,\s*([A-Z]{1,3}|\d{1,2}))*\s*,?$")
SEX = re.compile(r"\((?:M|F|X|U|N|NB)\)(\s*,\s*B)?$")
TAIL = re.compile(r"(?:^|[\s,])\((?:M|F|X|U|N|NB)\)\s*,?(?:\s*B)?$|^B$")            # the end of a name: "(M),", "MD, (F), B" or "B"
HOURS = re.compile(r"^(?:Mo|Tu|We|Th|Fr|Sa|Su|M|T|W|F|SA|SU|TH)\b[A-Za-z,\- ]*\d{1,2}:\d{2}|^(?:Open )?24 Hours", re.I)
ACCEPT = re.compile(r"^(?:(?:Does )?Not )?Accept(?:s|ing)?\b.*(?:Patients?|New|Existing|Male|Female)|^No New Patients", re.I)
LABELS = layouts.SHARED["labels"]                          # printed label -> field
LABEL = re.compile(r"^([A-Z][A-Za-z/&()\- ]{2,40}?)\s*:\s*(.*)$")
STREET = re.compile(r"^(?:\d|P\.?\s?O\.? |Ste |Suite |Unit |Bldg |One )", re.I)


WEB = re.compile(r"^(?:https?:/|www\.)\S*$|^(?:https?://)?[\w\-]+(?:\.[\w\-]+)+(?:/\S*)?$")
MAIL = re.compile(r"^[^\s@]+@[^\s@]+$")
SMALL = {"of", "and", "the", "for", "in", "at", "to", "by", "on", "with", "or", "a", "an", "de", "la", "las", "los", "el", "del", "y", "e", "en", "van", "von", "da", "di", "dba", "as", "from", "per"}
PHRASES = {"prefernottodisplay": "prefer not to display", "nowebsiteaddress": "no website address", "nowebsite": "no website", "notavailable": "Not Available", "notavailable/unknown": "Not Available/Unknown"}


def join_words(parts):
    """Lines of capitalized words. A line that starts small goes on with a word broken at the line end: Derma / tology."""
    out = ""
    for p in parts:
        broken = p[:1].islower() and out[-1:].isalpha() and re.match(r"\w+", p).group() not in SMALL
        out += p if broken or not out else " " + p
    return out


def join_heading(a, b):
    """Headings are printed in Title Case, so a line that starts small goes on with a broken word: Facilit / y, Enferm / ería."""
    return (a + b if b[:1].islower() and a[-1:].isalpha() else a + " " + b).strip()


def join_web(parts):
    """Web and email addresses are cut anywhere at the line end, so the lines go together without a space."""
    out = [""]
    for p in parts:
        done = re.search(r"\w\.[A-Za-z]{2,}(?:/\S*)?$", out[-1])
        if done and (re.match(r"https?:|www\.", p) or "@" in p and "@" in out[-1]):
            out.append("")
        out[-1] += re.sub(r"\.\s+(?=(?:com|org|net|gov)\b)", ".", p)
    return " ".join(PHRASES.get(re.sub(r"\s", "", o).lower(), o) for o in out if o)


def find_csz(lines, i):
    """City, state and ZIP at line i, or broken over lines i and i+1. -> (match, lines used)."""
    m = CSZ.match(lines[i].text)
    if m and ("," in m.group(0) or not re.search(r"\d", m.group(1))):      # not "521 Parnassus Ave FL 40648"
        return m, 1
    if i + 1 < len(lines) and (not lines[i + 1].gap or (lines[i + 1].page, lines[i + 1].col) != (lines[i].page, lines[i].col)) and not re.search(r"\d", lines[i].text) and not CITY.match(lines[i + 1].text):
        m = CSZ.match(lines[i].text + " " + lines[i + 1].text)
        if m and "," in lines[i].text + lines[i + 1].text and not lines[i].text[:1].isdigit():
            return m, 2
    return None, 0


def web_starts(lines, i):
    """A web or email address without a label, whole or going on in the next line."""
    t = re.sub(r"\.\s+(?=(?:com|org|net|gov)\b)", ".", lines[i].text)
    if WEB.match(t) or MAIL.match(t):
        return True
    after = lines[i + 1] if i + 1 < len(lines) else None
    return bool(re.fullmatch(r"[a-z0-9\-]{12,}", t) and after and not after.gap and re.fullmatch(r"[a-z0-9\-]*\.(?:com|org|net|gov)", after.text))


def next_address(lines, i):
    """Does an address start at line i? It must reach its city line within four lines, with no gap or label between."""
    if LABEL.match(lines[i].text) or PHONE.search(lines[i].text):
        return False
    for j in range(i, min(i + 4, len(lines))):
        l = lines[j]
        if j > i and (l.gap or l.bold or l.heading or LABEL.match(l.text)):
            return False
        if find_csz(lines, j)[0]:
            return j > i or bool(l.gap)
    return False


def split_names(bold):
    """The bold lines above a provider's details -> name, group, provider ID."""
    name, group, pid, where = [], [], "", "name"
    for t in bold:
        m = PID.match(t)
        if m:
            pid, where = m.group(1) or "", "id"
        elif where == "id":
            if re.fullmatch(r"\d+|(?=\S*\d)[A-Z0-9\-]+", t):
                pid += t
        elif t.lower().startswith("group name"):
            where = "group"
            group.append(t.split(":", 1)[-1].strip())
        elif where == "group":
            group.append(t)
        else:
            name.append(t)
            if SEX.search(" ".join(name)) and not t.endswith(","):       # "Rori, DO, (F)," goes on with "B" on the next line
                where = "group"
    return join_words(name), join_words([g for g in group if g]), pid


NO_HEADING = {"specialty": "", "county": "", "state": ""}


def rows_from(pages, head=None) -> tuple[list[dict], list[tuple]]:
    """Read pages in order. -> rows, and the lines that belong to no provider. head: the headings that hold where the first page starts; it is kept up to date."""
    lines, meta = [], {}
    for p in pages:
        meta[p.num] = p
        if p.kind == "list":
            lines += p.lines
    rows, orphans = [], []
    cur = None
    head = NO_HEADING.copy() if head is None else head
    last_head = None

    def close():
        nonlocal cur
        if cur:
            r = cur
            if r["_bold"]:
                r["name"], r["group"], pid = split_names(r["_bold"])
                r["provider_id"] = pid or r["provider_id"]
            r["address"], r["codes"] = join_words(r.pop("_addr")), r["codes"].strip(" ,")
            if "symbols" in r["fields"]:
                r["fields"]["symbols"] = ["; ".join(dict.fromkeys(r["fields"]["symbols"]))]
            r["fields"] = {k: (join_web if k in ("web", "email") else " ".join)(v).strip() for k, v in r["fields"].items()}
            if r["fields"].get("county") and r["county_from"] != "heading":                  # printed with the provider itself in Ohio
                r["county"], r["county_from"] = r["fields"]["county"].title(), "entry"
            del r["_bold"], r["_state"], r["_field"]
            if r["npi"] or r["provider_id"] or r["city"] or (r["phone"] and r["name"]):
                rows.append(r)
            else:
                orphans.append((r["page"], r["name"]))
        cur = None

    def new(l, **keep):
        m = meta[l.page]
        return {"page": l.page, "col": l.col + 1, "y": l.y, "layout": m.layout, "section": m.section,
                "print_state": head["state"] or m.state, "county": head["county"] or m.county, "county_from": "heading" if head["county"] else "page head" if m.county else "", "specialty": head["specialty"],
                "name": "", "group": "", "provider_id": "", "npi": "", "license": "", "address": "", "city": "", "state": "", "zip": "",
                "phone": "", "codes": "", "notes": "", "accepting": "", "more_address": False, "fields": {}, "seen": [],
                "_bold": [], "_addr": [], "_state": "name", "_field": None, **keep}

    i = 0
    while i < len(lines):
        l = lines[i]
        t = l.text
        if l.marks and not t:                                   # the symbols alone, under a long name
            if cur:
                cur["fields"].setdefault("symbols", []).extend(l.marks)
            i += 1
            continue
        style = layouts.names(meta[l.page].layout)
        five = style["style"] == "size"                         # California: names are larger, not bold
        if l.heading:
            close()
            joined = last_head == (l.heading, l.page, l.col)
            if last_head and not joined and last_head[0] == l.heading and not t.startswith(head[l.heading]):
                joined = True                       # nothing stands between them: a heading cut by the end of a column or page, "Medicina" / "Interna"
            head[l.heading] = join_heading(head[l.heading], t) if joined else t
            last_head = (l.heading, l.page, l.col)
            i += 1
            continue
        last_head = None
        big = l.size >= style["at_least"] and not l.italic if five else l.bold
        top = i > 0 and (lines[i - 1].page, lines[i - 1].col) != (l.page, l.col)         # first in its column
        if cur and big and CODES.match(t) and top and cur["codes"].endswith(","):        # "W, EB, IB, / R, S, T" cut by a column end
            cur["codes"] += " " + t
            i += 1
            continue
        st = cur["_state"] if cur else ""
        if l.marks and cur and not big:
            cur["fields"].setdefault("symbols", []).extend(l.marks)
        # --- a name starts a new row
        if big and not (st == "phone" and not l.gap and CODES.match(t)) and not (cur and cur["_field"] and not l.gap and CODES.match(t)):
            if not cur or st != "name":
                close()
                cur = new(l)
            if five:
                cur["name"] = (cur["name"] + " " + t).strip()
            else:
                cur["_bold"].append(t)
                m = PID.match(t)
                if m and m.group(1):
                    cur["seen"].append(("pid", m.group(1), l.page))
            cur["notes"] = ",".join(x for x in (cur["notes"], l.notes) if x)
            if l.marks:
                cur["fields"].setdefault("symbols", []).extend(l.marks)
            i += 1
            continue
        if not cur:
            orphans.append((l.page, t))
            i += 1
            continue
        if st == "name" and not five and cur["_bold"] and not l.gap and TAIL.search(t) and split_names(cur["_bold"])[1:] == ("", ""):
            cur["_bold"].append(t)                                       # the end of the name, printed without bold in Indiana
            i += 1
            continue
        if st == "name" and not five and cur["_bold"] and not PID.match(t) and not NPI.match(t):
            # "AMH Tier: 3" or "FQHC: Cumberland Family / Medical Center" can stand between the name and the group or ID
            ahead = next((x for x in lines[i + 1:i + 4] if x.bold), None)
            if ahead and re.match(r"Group Name|Provider ID", ahead.text) and (cur["_field"] or LABEL.match(t)):
                m = LABEL.match(t)
                if m:
                    cur["_field"] = m.group(1).lower().replace(" ", "_")
                cur["fields"].setdefault(cur["_field"], []).append(m.group(2) if m else t)
                i += 1
                continue
        if cur["_field"] == "accepting" and re.match(r"Patients(?=[A-Z])", t):              # printed without a break: "PatientsAreas of Expertise:"
            cur["accepting"], t = cur["accepting"] + " Patients", t[8:]
        m = PID.match(t)
        if m and st in ("name", "id"):
            cur["provider_id"], cur["_state"], cur["_field"] = m.group(1) or "", "id", None
            if m.group(1):
                cur["seen"].append(("pid", m.group(1), l.page))
            i += 1
            continue
        if st == "id" and t.isdigit() and len(t) <= 12 and l.italic:
            cur["provider_id"] += t
            i += 1
            continue
        m = NPI.match(t)
        if m:
            num, used = m.group(1), 1
            if not num and i + 1 < len(lines) and re.fullmatch(r"\d{10}", lines[i + 1].text):
                num, used = lines[i + 1].text, 2
            if num:
                if len(num) == 10:
                    cur["seen"].append(("npi", num, l.page))
                cur["more_npis"] = cur.get("more_npis", 0) + bool(cur["npi"])
                cur["npi"] = cur["npi"] or num
            cur["_state"], cur["_field"] = "address", None
            i += used
            continue
        if t.startswith("State License"):
            cur["license"] = t.split("#", 1)[-1].strip()
            cur["_state"] = "address"
            i += 1
            continue
        # --- a further address of the same provider
        if cur["city"] and (l.gap or (not five and STREET.match(t))) and next_address(lines, i):
            was = cur
            close()
            cur = new(l, **{k: was[k] for k in ("name", "group", "provider_id", "npi", "license", "notes")}, more_address=True)
            cur["_state"] = "address"
            if "symbols" in was["fields"]:
                cur["fields"]["symbols"] = [was["fields"]["symbols"]]
        if not cur["city"]:
            m, used = find_csz(lines, i)
            if m:
                cur["city"], cur["state"], cur["zip"] = m.group(1).strip(" ,"), m.group(2), m.group(3)
                cur["seen"].append(("zip", m.group(3)[:5], lines[i + used - 1].page))
                cur["_state"], cur["_field"] = "phone", None
                i += used
                continue
        elif CITY.match(t):
            cur["extra_city"] = cur.get("extra_city", 0) + 1
            cur["seen"].append(("zip_extra", re.search(r"\d{5}", t).group(), l.page))
        if t.startswith("Phone:"):
            d = re.sub(r"\D", "", t)
            t = f"({d[:3]}) {d[3:6]}-{d[6:]}" if len(d) == 10 else t
        ph = PHONE.search(t)
        lab = LABEL.match(t)
        if ph and (ph.start() <= 1 or ph.start() == 2 and t.startswith("1-")):
            waits = cur["_field"] == "after_hours_phone" and not cur["fields"].get("after_hours_phone", [""])[-1]
            cur["seen"].append(("phone", re.sub(r"\D", "", ph.group()), l.page))
            rest = t[ph.end():].strip().lstrip(" ,")
            if waits:
                cur["fields"]["after_hours_phone"].append(ph.group())
            elif rest.lower().startswith("fax"):
                cur["fields"].setdefault("fax", []).append(ph.group())
            elif not cur["phone"]:
                cur["phone"], cur["codes"] = ph.group(), rest
                cur["_state"] = "phone"
            else:
                cur["fields"].setdefault("other_phones", []).append(ph.group())
            cur["_field"] = None if not waits else "after_hours_phone"
            i += 1
            continue
        m = MISPRINT.match(t)
        if m and cur["city"] and not cur["phone"] and cur["_state"] == "phone":
            cur["phone"], cur["codes"], cur["misprint"] = m.group(), t[m.end():].strip(" ,"), "phone"
            i += 1
            continue
        if t.startswith(",") and cur["city"] and not cur["phone"] and not cur["codes"] and CODES.match(t):       # codes without a phone
            cur["codes"] = t.strip(" ,")
            i += 1
            continue
        if cur["phone"] and not l.gap and CODES.match(t) and (cur["_state"] == "phone" or t.startswith(",")):
            cur["codes"] = (cur["codes"].rstrip(" ,") + ", " + t.lstrip(" ,")).lstrip(" ,")
            i += 1
            continue
        if cur["_field"] in ("web", "email") and not l.gap and " " not in t and not (lab and lab.group(1).lower() in LABELS):
            now = join_web(cur["fields"][cur["_field"]])
            if "@" in t and cur["_field"] == "web" and re.search(r"\.[a-z]{2,}(?:/\S*)?$", now):
                cur["_field"] = "email"
            elif re.search(r"\.[a-z]{2,}/?$", now) and re.match(r"[A-Z][a-z]", t):
                cur["_field"] = "unplaced"
            cur["fields"].setdefault(cur["_field"], []).append(t)
            i += 1
            continue
        if cur["phone"] and not re.search(r"[A-Za-z0-9]", t):        # a line of signs only, explained in the page foot
            cur["codes"] = (cur["codes"] + " " + t).strip()
        elif ACCEPT.match(t):
            cur["accepting"] += "; " * bool(cur["accepting"]) + t                # "Accepting New Patients" and "Does Not Accept Male Patients" can both be printed
            cur["_field"], cur["_state"] = "accepting", "tail"
        elif (cur["city"] or cur["phone"]) and web_starts(lines, i):              # printed without a label
            cur["_field"], cur["_state"] = "email" if "@" in t else "web", "tail"
            cur["fields"].setdefault(cur["_field"], []).append(t)
        elif HOURS.match(t):
            cur["fields"].setdefault("hours", []).append(t)
            cur["_field"], cur["_state"] = "hours", "tail"
        elif lab and (cur["city"] or lab.group(1).lower() in LABELS):
            key = LABELS.get(lab.group(1).lower())
            if not key and cur["_field"] in ("languages", "medical_group"):
                cur["fields"][cur["_field"]].append(t)
            else:
                key = key or lab.group(1).strip().lower().replace(" ", "_")
                cur["fields"].setdefault(key, []).append(lab.group(2))
                cur["_field"] = key
            if ph:
                cur["seen"].append(("phone", re.sub(r"\D", "", ph.group()), l.page))
            cur["_state"] = "tail"
        elif not cur["city"] and cur["_state"] in ("name", "id", "address"):
            cur["_addr"].append(t)
            cur["_state"] = "address"
        elif cur["_field"] == "accepting":
            if t.lower() in ("only", "patients", "patients only", "existing patients only"):
                cur["accepting"] += " " + t
            else:
                cur["fields"].setdefault("unplaced", []).append(t)
        elif cur["_field"]:
            if ph:
                cur["seen"].append(("phone", re.sub(r"\D", "", ph.group()), l.page))
            cur["fields"].setdefault(cur["_field"], []).append(t)
        elif layouts.SPECS.get(meta[l.page].layout, {}).get("text_after_phone") and cur["phone"] and not cur["fields"]:
            cur["specialty"] = (cur["specialty"] + " " + t).strip()
        else:
            cur["fields"].setdefault("unplaced", []).append(t)
        i += 1
    close()
    return rows, orphans
```

### grid.py: tables with lines and national vendors

```python
"""Directories printed as a ruled table: one row of the table -> one row per provider."""
from __future__ import annotations

import re

import layouts

HEAD = layouts.SPECS["table"]["columns"]                  # field, and the headings that stand for it
VENDORS = layouts.SPECS["vendors"]
PHONE = re.compile(r"\(?\b\d{3}\)?[ .\-]*\d{3}[ .\-]*\d{4}\b")


def clean(c):
    return re.sub(r"\s+", " ", c or "").strip()


def header(cells):
    """Column number -> field, when the row is a heading row."""
    found, used = {}, set()
    for i, c in enumerate(cells):
        for f, rx in HEAD:
            if f not in used and re.search(rx, c, re.I):
                found[i] = f
                used.add(f)
                break
    return found if set(layouts.SPECS["table"]["recognize"]["headings"]) <= used else {}


def tables(doc, num):
    """All tables of a page as clean rows; columns empty in every row are dropped."""
    for t in doc[num - 1].find_tables().tables:
        rows = [[clean(c) for c in r] for r in t.extract()]
        keep = [i for i in range(t.col_count) if any(r[i] for r in rows)]
        yield [[r[i] for i in keep] for r in rows]


def find_header(doc):
    """The heading row, printed on the first pages only in some lists. A heading over two or three lines is joined."""
    for n in range(1, min(len(doc), 4) + 1):
        for rows in tables(doc, n):
            for k in (1, 2, 3):
                h = header([" ".join(c for c in col if c) for col in zip(*rows[:k])])
                if h and (k == 1 or not PHONE.search(" ".join(rows[k - 1]))):
                    return h, len(rows[0])
    return {}, 0


def read(doc, num, head, width):
    out, phones = [], []
    for rows in tables(doc, num):
        for r in rows:
            here = header(r)
            if here:
                head, width = here, len(r)
                continue
            if len(r) != width or not PHONE.search(" ".join(r)):
                continue
            d = {f: r[i] for i, f in head.items()}
            for f, rx in (("phone", PHONE.pattern), ("zip", r"^\d{5}(-\d{4})?$"), ("state", r"^[A-Z]{2}$")):     # a cell can slip into the next column
                if f in head.values() and not re.search(rx, d.get(f, "")):
                    d[f] = next((c for c in r if re.search(rx, c)), d.get(f, ""))
            if not d.get("name"):
                d["name"] = next((c for c in r[:3] if re.search(r"[A-Za-z]{3}", c)), "")
            m = re.match(r"^(.*?)\s+([A-Z][A-Za-z .'\-]+), ([A-Z]{2})\s+(\d{5})", d.get("address", ""))
            if not d.get("city") and m:                       # street and city share a cell: split at the last street word later
                d["address_full"] = d["address"]
                d["state"], d["zip"] = m.group(3), m.group(4)
            z = re.match(r"^(\d{5})\s+(\S.*)$", d.get("zip", ""))
            if z:
                d["zip"], d["county"] = z.group(1), z.group(2)
            ph = PHONE.findall(d.get("phone", ""))
            phones += [re.sub(r"\D", "", p)[-10:] for p in ph]
            out.append({"page": num, "col": 1, "y": 0, "layout": "table", "section": "", "print_state": "", "county": d.get("county", ""),
                        "specialty": d.get("specialty", ""), "name": d.get("name", ""), "group": "", "provider_id": "", "npi": "", "license": "",
                        "address": d.get("address", ""), "city": d.get("city", ""), "state": d.get("state", ""), "zip": d.get("zip", ""),
                        "phone": ph[0] if ph else "", "codes": "", "notes": "", "accepting": d.get("accepting", ""), "more_address": False,
                        "fields": {k: d[k] for k in ("email", "web", "languages", "ages", "text") if d.get(k)},
                        "seen": [("phone", re.sub(r"\D", "", p)[-10:], num) for p in ph]})
    return out


def vendors(doc, num):
    """The page "National Vendors": Provider(s), Phone Number, WebSite. A service is printed over its vendors; a name can take several lines."""
    cells = []
    for b in doc[num - 1].get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                if s["text"].strip():
                    cells.append((s["bbox"][0], s["origin"][1], clean(s["text"])))
    head = [(x, y) for x, y, t in cells if t == VENDORS["recognize"]["phone_heading"]]
    web = [(x, y) for x, y, t in cells if re.fullmatch(VENDORS["recognize"]["web_heading"], t)]
    if not head or not web:
        return []
    px, wx, top = head[0][0], web[0][0], head[0][1]
    under = sorted((c for c in cells if c[1] > top + 3), key=lambda c: (c[1], c[0]))
    left = [c for c in under if c[0] < px - 5]
    keys = [c for c in under if abs(c[0] - px) < 5 and (PHONE.search(c[2]) or c[2].lower().startswith("see web"))]
    out, service = [], ""
    for i, (_, y, phone) in enumerate(keys):
        before = keys[i - 1][1] if i else top
        after = keys[i + 1][1] if i + 1 < len(keys) else 9999
        mine = [c for c in left if y - 2 <= c[1] < after - 2]
        name, last = [], y
        for c in mine:                                     # the name goes on while the lines are close
            if c[1] - last > 17:
                break
            name.append(c[2])
            last = c[1]
        over = [c[2] for c in left if before + 2 < c[1] < y - 2]
        gap = [c[2] for c in left if before + 2 < c[1] < y - 2 and c[1] > ends]  if i else over
        service = " ".join(gap) or service
        ends = last
        site = "".join(c[2] for c in under if abs(c[0] - wx) < 5 and y - 2 <= c[1] < after - 2)
        ph = PHONE.findall(phone)
        out.append({"page": num, "col": 1, "y": round(y, 1), "layout": "vendors", "section": VENDORS["section"], "print_state": "", "county": "", "specialty": service,
                    "name": " ".join(name), "group": "", "provider_id": "", "npi": "", "license": "", "address": "", "city": "", "state": "", "zip": "",
                    "phone": ph[0] if ph else "", "codes": "", "notes": "", "accepting": "", "more_address": False, "fields": {"web": site} if site else {},
                    "seen": [("phone", re.sub(r"\D", "", p)[-10:], num) for p in ph]})
    return out
```

### lost_words.py: every printed word against the entries

```python
"""Every word of a page against the rows, without any of the reader's filters: which printed words are in no field?

    bin/py providers/lost_words.py v3-all 600

The words come from pdfium straight from the page, nothing left out. A page's rows are its own and those of the page before (a row can go on over
the page end) and after (a heading at the bottom). What remains is counted by word and by page. The 300 test pages are left out."""
import gzip
import json
import random
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pypdfium2 as pdfium

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps  # noqa: E402

LABELS = set("group name provider id npi hours web address ages treated language languages spoken staff interpreter hospital affiliations areas of expertise state license medical telemedicine "
             "telehealth cultural competency after phone fax email accepting new patients genders website symbols".split())


def tokens(t: str) -> list:
    return re.findall(r"[^\W_]{2,}", t.lower().replace("\u00ad", "").replace("\ufffe", ""))


def look(job):
    path, nums = job
    with gzip.open(steps.file_of(RUN, path), "rt") as h:
        d = json.load(h)
    pdf, by, foot, out = pdfium.PdfDocument(str(steps.ROOT / path)), defaultdict(list), {c["page"]: c.get("foot", 0) for c in d["checks"]}, []
    kind = {c["page"]: c["kind"] for c in d["checks"]}
    for r in d["rows"]:
        by[r["page"]].append(r)
    for n in nums:
        page = pdf[n - 1]
        words = Counter(tokens(page.get_textpage().get_text_range()))
        text = json.dumps([[v for k, v in r.items() if k not in ("seen", "layout")] for k in (n - 1, n, n + 1) for r in by[k]], ensure_ascii=False) + " " + (d.get("feet", [""])[foot.get(n, 0)] if d.get("feet") else "")
        have = Counter(tokens(text))
        glued = re.sub(r"[^\w]", "", text.lower())                       # words cut by a line end are whole in the rows
        lost = [w for w, k in words.items() if w not in have and w not in LABELS and w not in glued]
        out.append((path, n, kind.get(n, "not read"), len(by[n]), sum(words.values()), lost))
    return out


RUN = sys.argv[1] if len(sys.argv) > 1 else "v3-all"
if __name__ == "__main__":
    test = {(t["path"], t["page"]) for t in json.loads((steps.HERE if hasattr(steps, "HERE") else Path(__file__).resolve().parent).joinpath("score/sets.json").read_text())["test"]}
    rnd, jobs = random.Random(7), defaultdict(list)
    files = [json.load(gzip.open(f, "rt")) for f in ()]
    layouts = json.loads((steps.OUT / RUN.replace("-all", "") / "layouts.json").read_text())
    docs = steps.documents()
    pages = [(g["path"], n) for g in layouts if steps.file_of(RUN, g["path"]).exists() for n in docs[g["path"]] if (g["path"], n) not in test]
    for p, n in rnd.sample(pages, int(sys.argv[2]) if len(sys.argv) > 2 else 600):
        jobs[p].append(n)
    seen, kinds, worst, total, gone = Counter(), Counter(), [], 0, 0
    where = {}
    with ProcessPoolExecutor(3) as ex:
        for res in ex.map(look, jobs.items()):
            for path, n, kind, rows, words, lost in res:
                kinds[kind] += 1
                if kind == "list":
                    total, gone = total + words, gone + len(lost)
                    for w in lost:
                        seen[w] += 1
                        where.setdefault(w, (path.split("/")[-1], n))
                    worst.append((len(lost), path.split("/")[-1], n, rows, lost[:14]))
                elif words > 60 and kind != "index":
                    worst.append((len(lost), path.split("/")[-1], n, kind, lost[:14]))
    print(dict(kinds), f"list pages: {gone} of {total} words are in no field ({gone / max(total, 1):.3%})")
    print("words on most pages:", [(w, k, where[w]) for w, k in seen.most_common(25)])
    for w in sorted(worst, reverse=True)[:25]:
        print(w)
```

### score.py: the score

```python
"""The score of the readers: the share of printed providers that are read fully right.

    bin/py providers/score.py sets                 draw the dev and test pages once (providers/score/sets.json); never drawn again
    bin/py providers/score.py run full-all dev     score the results of a run on a set
    bin/py providers/score.py compare full-all v3-all dev      two scores side by side; refused when they don't cover the same pages

A provider is fully right when name, NPI, address, city, state, ZIP and phone all match the PDF. Automatically this is judged by a second,
unrelated PDF reader (pdfium): it must find the same fields, whole and in the same order, in the same column. A provider that is printed but was not
read counts as wrong, and so does every provider on a page where nothing was read. A person's review of the test pages is the stronger measure.
"""
from __future__ import annotations

import ctypes
import gzip
import json
import random
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pymupdf
import pypdfium2 as pdfium
import pypdfium2.raw as raw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reader  # noqa: E402
import steps  # noqa: E402

HOME = Path(__file__).resolve().parent / "score"
SETS = HOME / "sets.json"
TEST = {"3 columns": 140, "5 columns": 80, "4 columns": 60, "New Jersey dentists": 20}
FIRST = {"3 columns": 20, "5 columns": 20, "4 columns": 20}
DEV = {"3 columns": 1200, "5 columns": 500, "4 columns": 300, "New Jersey dentists": 150}


def flat(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def page_text(doc, pdf, num: int, layout: str) -> tuple[str, dict]:
    """The text of the list on a page in the order it is stored in the PDF, by pdfium: without page head and foot, and without raised note numbers.

    -> letters and digits only, and for each place where a printed line starts its style: (bold, size, distance to the line before)."""
    p = reader.read(doc, num, layout)
    if p.kind != "list" or p.layout in ("vendors", ""):
        return "", {}
    H, tp = doc[num - 1].rect.height, pdf[num - 1].get_textpage()
    low, high, out, lines = H - p.body[3], H - p.body[1], [], {}
    left, bottom, right, top, flags = *(ctypes.c_double() for _ in range(4)), ctypes.c_int()
    font, was_y, was_x = ctypes.create_string_buffer(120), None, 0.0
    for i in range(tp.count_chars()):
        c = chr(raw.FPDFText_GetUnicode(tp, i)).lower()
        size = raw.FPDFText_GetFontSize(tp, i)
        if not c.isalnum() or not c.isascii() or size < 5.5:
            continue
        raw.FPDFText_GetCharBox(tp, i, left, right, bottom, top)
        if not low < (top.value + bottom.value) / 2 < high:
            continue
        y = bottom.value
        if was_y is None or left.value < was_x - 2 or abs(y - was_y) > 5:
            raw.FPDFText_GetFontInfo(tp, i, font, 120, flags)
            lines[len(out)] = (b"Bold" in font.value, round(size, 1), round(was_y - y, 1) if was_y is not None else 999)
        was_y, was_x = y, left.value
        out.append(c)
    return "".join(out), lines


SEX_FIRST = re.compile(r"^\((?:M|F|X|U|N|NB)\)|^B$")                # the end of a person's name, read as the start of the group


def fits(r: dict, text: str, at: int, lines: dict) -> tuple[str, int]:
    """Is the provider r printed at this place, whole and with nothing left over? -> "" or what does not fit, and how far it got."""
    if at not in lines:
        return "first word", 0
    pos, done = at, 0
    if not r["more_address"]:
        before = max((k for k in lines if k < at), default=None)
        if before is not None and lines[before][:2] == lines[at][:2] and lines[at][0] and 0 < lines[at][2] < lines[at][1] * 1.4:
            return "a line of the name is missing", 1
        pos += len(flat(r["name"]))
        parts = [("group", ("", "groupname"), flat(r["group"])), ("provider ID", ("providerid", "provider", ""), flat(r["provider_id"])), ("npi", ("npi",), r["npi"])]
        for what, labels, v in parts:
            if not v:
                continue
            for lab in labels:
                skip = re.match(r"(?:amhtier\d?|fqhc.{0,60}?|pcpid.{0,20}?)(?=" + lab + v + ")", text[pos:pos + 200])
                k = pos + (skip.end() if skip else 0)
                if text.startswith(lab + v, k):
                    if what != "npi" and k not in lines:
                        return "name and group", 2
                    pos = k + len(lab + v)
                    done += 1
                    break
            else:
                return what, 2 + done
        if SEX_FIRST.match(r["group"]):
            return "name and group", 2
        lic = re.match(r"statelicense", text[pos:])
        if lic:
            v = flat(r["license"])
            if not text.startswith("statelicense" + v, pos):
                return "license", 5
            pos += len("statelicense" + v)
    if r["address"]:
        a = flat(r["address"])
        if not text.startswith(a, pos):
            return "address", 6
        pos += len(a)
    c = flat(r["city"] + r["state"] + r["zip"])
    if c:
        if not text.startswith(c, pos):
            return "city, state, ZIP" if r["address"] else "address", 7
        pos += len(c)
    ph = re.sub(r"\D", "", r["phone"])[-10:]
    if ph:
        k = text.find(ph, pos, pos + 16)
        if k < 0 or text[pos:k] not in ("", "1", "phone"):
            return "phone", 8
    elif re.match(r"(?:1|phone)?[2-9]\d{9}", text[pos:]) and c:
        return "phone", 8
    if not r["npi"] and not r["more_address"] and re.search(r"npi\d{10}", text[at:pos]):
        return "npi", 9
    return "", 10


def judge(rows: list[dict], text: str, lines: dict) -> list[str]:
    """For each row "" when all main fields are confirmed in the text, or what is not. Every printed place confirms one row only."""
    out, used, place, parent = [], set(), {}, None
    todo = [i for i, r in enumerate(rows) if not r["more_address"]]
    out = [""] * len(rows)
    for i in todo:
        r, key, best = rows[i], flat(rows[i]["name"]), ("name", -1)
        k = text.find(key) if key else -1
        while k >= 0:
            if k not in used:
                why, far = fits(r, text, k, lines)
                if not why:
                    used.add(k)
                    place[i], best = k, ("", 10)
                    break
                if far > best[1]:
                    best = (why, far)
            k = text.find(key, k + 1)
        out[i] = best[0]
    for i, r in enumerate(rows):
        if not r["more_address"]:
            parent = i
            continue
        key, best = flat(r["address"] + r["city"]), ("address", -1)
        k = text.find(key) if key else -1
        while k >= 0:
            if k not in used:
                why, far = fits(r, text, k, lines)
                if not why and parent is not None and parent in place:           # its provider must be the last name printed before it
                    last = max((p for p in place.values() if p < k), default=-1)
                    why, far = ("belongs to another provider", 9) if last != place[parent] else ("", 10)
                if not why:
                    used.add(k)
                    best = ("", 10)
                    break
                if far > best[1]:
                    best = (why, far)
            k = text.find(key, k + 1)
        out[i] = best[0]
    return out


def text_for(doc, pdf, n: int, layout: str) -> tuple[str, dict]:
    """The page and the start of the next one, because a provider can go on over the page end."""
    text, lines = page_text(doc, pdf, n, layout)
    if n < len(doc):
        t2, l2 = page_text(doc, pdf, n + 1, layout)
        lines |= {k + len(text): v for k, v in l2.items()}
        text += t2
    return text, lines


def score_document(run: str, path: str, pages: list[int]) -> list[dict]:
    f = steps.file_of(run, path)
    with gzip.open(f, "rt") as h:
        d = json.load(h)
    rows, checks = defaultdict(list), {c["page"]: c for c in d["checks"]}
    for r in d["rows"]:
        rows[r["page"]].append(r)
    full = str(steps.ROOT / path)
    doc, pdf, out = pymupdf.open(full), pdfium.PdfDocument(full), []
    for n in pages:
        c = checks.get(n)
        if not c:
            continue
        m, p = c["missed"], c["printed"]
        missed = max(m.get("npi", 0), m.get("zip", 0)) if p.get("npi") or p.get("zip") else m.get("phone", 0)
        mine, why = rows[n], []
        if mine and mine[0]["layout"] not in ("table", "vendors", "New Jersey dentists"):        # there only the simpler checks: the PDF stores these lists in another order
            why = judge(mine, *text_for(doc, pdf, n, d["layout"]))
        else:
            why = ["" for _ in mine]
        why = [w or "; ".join(steps.row_problems(r)) for w, r in zip(why, mine)]
        out.append({"path": path, "page": n, "layout": d["layout"], "printed": len(mine) + missed, "found": len(mine), "right": sum(not w for w in why),
                    "why": [(i, w) for i, w in enumerate(why) if w], "missed": missed})
    return out


def run_with(run: str, path: str) -> str:
    """The documents outside the directories have a run of their own: extra-full-all beside full-all, extra-v3 beside v3-all."""
    for r in (run, "extra-" + run, "extra-" + run.removesuffix("-all")):
        if steps.file_of(r, path).exists():
            return r
    raise SystemExit(f"{path} is on the list but was not read in {run} or its extra run: no score without it")


def compare(a: str, b: str, which: str) -> None:
    """Two saved scores side by side, only if they cover exactly the same pages."""
    A, B = (json.loads((HOME / f"{r}_{which}.json").read_text()) for r in (a, b))
    pages = [{(x["path"], x["page"]) for x in s["pages"]} for s in (A, B)]
    if pages[0] != pages[1]:
        raise SystemExit(f"not comparable: {a} has {len(pages[0])} pages, {b} has {len(pages[1])}, and {len(pages[0] ^ pages[1])} are only in one of them")
    print(f"{which}, the same {len(pages[0])} pages")
    for l in A["layouts"]:
        x, y = A["layouts"][l], B["layouts"][l]
        print(f'  {l}: {a} {x["right"]} of {x["printed"]}, {b} {y["right"]} of {y["printed"]}')
    print("  all:", *(f'{r} {sum(v["right"] for v in s["layouts"].values())} of {sum(v["printed"] for v in s["layouts"].values())}' for r, s in ((a, A), (b, B))))


def score(run: str, which: str, workers: int = 4) -> dict:
    sets = json.loads(SETS.read_text())
    by = defaultdict(list)
    for x in sets[which]:
        by[x["path"]].append(x["page"])
    got = []
    with ProcessPoolExecutor(workers) as ex:
        for part in ex.map(score_document, [run_with(run, p) for p in by], by, by.values()):
            got += part
    lost = {(x["path"], x["page"]) for x in sets[which]} ^ {(x["path"], x["page"]) for x in got}
    if lost:
        raise SystemExit(f"{len(lost)} pages of the {which} set have no result in {run}: no score without them")
    size = sets["layout_pages"]
    out = {"run": run, "set": which, "layouts": {}}
    for l in {g["layout"] for g in got}:
        g = [x for x in got if x["layout"] == l]
        printed, found, right = (sum(x[k] for x in g) for k in ("printed", "found", "right"))
        docs = defaultdict(lambda: [0, 0])
        for x in g:
            docs[x["path"]][0] += x["right"]
            docs[x["path"]][1] += x["printed"]
        out["layouts"][l] = {"pages": len(g), "printed": printed, "found": found, "right": right, "score": right / max(1, printed), "found_share": found / max(1, printed),
                             "right_when_found": right / max(1, found), "why": Counter(w for x in g for _, w in x["why"]).most_common(), "missed": printed - found,
                             "worst": sorted((round(a / b, 3), p.split("/")[-1]) for p, (a, b) in docs.items() if b)[:5]}
    w = {l: size[l] * v["printed"] / max(1, v["pages"]) for l, v in out["layouts"].items()}        # printed providers each layout stands for
    out["score"] = sum(w[l] * v["score"] for l, v in out["layouts"].items()) / sum(w.values())
    out["pages"] = got
    return out


# ---------------------------------------------------------------- the page sets
def families(npis: dict[str, set]) -> list[list[str]]:
    """Documents that print many of the same providers belong together: the same region under another plan must not be in both sets."""
    up = {p: p for p in npis}

    def top(p):
        while up[p] != p:
            p = up[p]
        return p

    ps = sorted(npis)
    for i, a in enumerate(ps):
        for b in ps[i + 1:]:
            small = min(len(npis[a]), len(npis[b]))
            if small and len(npis[a] & npis[b]) >= .5 * small:
                up[top(a)] = top(b)
    out = defaultdict(list)
    for p in ps:
        out[top(p)].append(p)
    return sorted(out.values())


def facts(arg) -> tuple:
    """Of one read document: its NPIs (or names, where no NPIs are printed) and its pages with providers on them, read or not."""
    run, path = arg
    with gzip.open(steps.file_of(run, path), "rt") as h:
        d = json.load(h)
    pages = [c["page"] for c in d["checks"] if c["rows"] or c["printed"].get("npi") or c["printed"].get("zip")]
    return path, d["layout"], {r["npi"] or flat(r["name"]) + r["zip"] for r in d["rows"]} - {""}, pages


def draw(run: str = "full-all") -> dict:
    """Split the documents by family, a third for test, then draw pages: at most a few from one document. Pages seen while the readers were written stay out of test."""
    todo = [(r, p) for r in (run, "extra-" + run) for p in steps.documents() if steps.file_of(r, p).exists()]
    with ProcessPoolExecutor(4) as ex:
        got = [g for g in ex.map(facts, todo) if g[1] in TEST and g[3]]
    seen = {(r[0], r[1]) for db in ("sample", "extra") for r in sqlite3.connect(steps.OUT / db / "providers.db").execute("select path,page from pages")}
    reviews = steps.ROOT / "provider_review/reviews/reviews.jsonl"
    seen |= {(x["path"], x["page"]) for x in map(json.loads, reviews.read_text().splitlines())}
    layout, pages = {g[0]: g[1] for g in got}, {g[0]: g[3] for g in got}
    fam, rnd = families({g[0]: g[2] for g in got}), random.Random(steps.SEED)
    out = {"run": run, "families": len(fam), "layout_pages": Counter(), "dev": [], "test": [], "documents": {"dev": [], "test": []}}
    for g in got:
        out["layout_pages"][g[1]] += len(g[3])
    for l in TEST:
        if l == "New Jersey dentists":                         # all list the same dentists, so here only documents are kept apart
            fam = [[p] for p in layout if layout[p] == l]
        mine = [f for f in fam if Counter(layout[p] for p in f).most_common(1)[0][0] == l]
        rnd.shuffle(mine)
        total, taken, test = sum(len(pages[p]) for f in mine for p in f), 0, []
        for f in mine:                                         # families until a third of the pages is reached; a family that is too big stays in dev
            n = sum(len(pages[p]) for p in f)
            if taken + n <= total * .36:
                test += f
                taken += n
        dev = [p for f in mine for p in f if p not in test]
        for which, docs, want in (("test", test, TEST[l]), ("dev", dev, DEV[l])):
            free = {p: [n for n in pages[p] if which == "dev" or (p, n) not in seen] for p in docs}
            for p in free:
                rnd.shuffle(free[p])
            chosen, order = [], [p for p in docs for _ in free[p]]
            rnd.shuffle(order)
            most, used = max(4, 3 * want // max(1, len(docs))), Counter()
            for p in order:                                     # big documents come up more often, but none fills the set
                if len(chosen) < want and used[p] < most and free[p]:
                    chosen.append({"path": p, "page": free[p].pop(), "layout": l})
                    used[p] += 1
            for k, x in enumerate(chosen):
                x["first"] = which == "test" and k < FIRST.get(l, 0)
            out[which] += chosen
            out["documents"][which] += sorted(docs)
    return out


def main() -> None:
    if sys.argv[1] == "sets":
        if SETS.exists():
            sys.exit("sets.json is there already; the test pages are drawn only once")
        HOME.mkdir(exist_ok=True)
        s = draw()
        SETS.write_text(json.dumps(s, indent=1))
        print(s["families"], "families", dict(s["layout_pages"]))
        for w in ("dev", "test"):
            print(w, len(s["documents"][w]), "documents", Counter(x["layout"] for x in s[w]), "from", len({x["path"] for x in s[w]}), "documents")
        return
    if sys.argv[1] == "compare":
        compare(*sys.argv[2:5])
        return
    run, which = sys.argv[2], sys.argv[3]
    s = score(run, which)
    (HOME / f"{run}_{which}.json").write_text(json.dumps(s))
    print(f'{which}: {s["score"]:.2%} of printed providers fully right')
    for l, v in s["layouts"].items():
        print(f'  {l}: {v["right"]} of {v["printed"]} right ({v["score"]:.2%}), {v["missed"]} missed, {v["pages"]} pages;', "why:", v["why"][:8], "lowest:", v["worst"][:3] if which == "dev" else "")


if __name__ == "__main__":
    main()
```
