"""Temporal workflow for table extraction (src/table), one run per set of groups.

TableExtractionWorkflow(TableParams)
  1. activity table_tasks   -> the PDFs with tables in the groups
  2. per engine (pymupdf, then docling when engine == "both"): one extract_pdf activity per PDF, run in parallel
     (PARALLEL[engine] at a time), 2 attempts each; a PDF that fails twice is counted and the run goes on
  3. activity join_tables   -> join tables across page breaks, write table-extraction/index.csv (skipped if join=False or layout_only)
  query  state   -> {phase, engine, total, done, tables, errors, skipped, failed, failures[<=20], started_at}
  signal pause / resume (pauses between PDFs; running ones finish)
Workflow id: united-tables-<engine>-<groups>.  Task queue: united-tables (temporal/table_worker.py).
"""
import asyncio
from dataclasses import dataclass, field
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from table_activities import chunk_gate_groups, extract_pdf, join_tables, pick_score_sample, score_both_engines, table_tasks, teacher_repair_groups, tier1_eval_activity

QUEUE = "united-tables"
PARALLEL = {"pymupdf": 6, "docling": 3, "mineru": 1}      # Docling loads models per process: keep it small
TIMEOUT = {"pymupdf": timedelta(minutes=10), "docling": timedelta(minutes=90), "mineru": timedelta(hours=3)}


@dataclass
class TableParams:
    groups: list[str] = field(default_factory=lambda: ["01", "02", "03", "04", "05"])   # group numbers
    engine: str = "both"            # pymupdf | docling | mineru | both (= pymupdf then docling)
    limit: int = 0                  # 0 = every PDF
    force: bool = False             # redo PDFs that already have results
    layout_only: bool = False       # Docling layout pass only
    join: bool = True               # join tables across pages at the end
    rsi_repair: bool = False        # run Teacher LLM repair on uncertain_pages after extraction
    max_usd: float = 5.0            # hard dollar circuit-breaker for Teacher LLM calls
    model: str = "fireworks:accounts/fireworks/models/deepseek-v4p1-flash"  # Fireworks DeepSeek V4.1 Flash (Vision, serverless)


@workflow.defn
class TableExtractionWorkflow:
    def __init__(self) -> None:
        self.s = {"phase": "starting", "engine": "", "total": 0, "done": 0, "tables": 0, "errors": 0, "skipped": 0,
                  "failed": 0, "failures": [], "rsi_repair": None, "started_at": None}
        self.paused = False

    @workflow.query
    def state(self) -> dict:
        return self.s

    @workflow.signal
    def pause(self) -> None:
        self.paused = True

    @workflow.signal
    def resume(self) -> None:
        self.paused = False

    @workflow.run
    async def run(self, p: TableParams) -> dict:
        s = self.s
        s["started_at"] = workflow.now().isoformat()
        tasks = await workflow.execute_activity(table_tasks, args=[p.groups, p.limit], start_to_close_timeout=timedelta(minutes=2))
        engines = ["pymupdf", "docling"] if p.engine == "both" else [p.engine]
        for eng in engines:
            s.update(phase=f"extracting ({eng})", engine=eng, total=len(tasks), done=0)
            sem = asyncio.Semaphore(PARALLEL[eng])

            async def one(t: dict) -> None:
                async with sem:
                    await workflow.wait_condition(lambda: not self.paused)
                    try:
                        r = await workflow.execute_activity(extract_pdf, args=[eng, t, p.force, p.layout_only],
                                                            start_to_close_timeout=max(TIMEOUT[eng], timedelta(seconds=t.get("timeout_s", 0) + 120)),
                                                            retry_policy=RetryPolicy(maximum_attempts=2))
                        s["tables"] += r["tables"]
                        s["errors"] += r["errors"]
                        s["skipped"] += r["skipped"]
                    except Exception as e:  # noqa: BLE001 - failed twice: count it, keep going
                        s["failed"] += 1
                        if len(s["failures"]) < 20:
                            s["failures"].append({"pdf": f"{t['group']}/{t['document_id']}", "engine": eng, "error": str(e)[:200]})
                    s["done"] += 1
            await asyncio.gather(*(one(t) for t in tasks))
        if p.join and not p.layout_only:
            s["phase"] = "joining pages"
            await workflow.execute_activity(join_tables, args=[p.engine, p.limit], start_to_close_timeout=timedelta(minutes=30))
        if p.rsi_repair and not p.layout_only:
            s["phase"] = f"RSI teacher repair ({p.model})"
            s["rsi_repair"] = await workflow.execute_activity(
                teacher_repair_groups,
                args=[p.groups, p.max_usd, p.model],
                start_to_close_timeout=timedelta(minutes=30),
                retry_policy=RetryPolicy(maximum_attempts=1),
            )
        s["phase"] = "done"
        return s


@dataclass
class ChunkGateParams:
    groups: list[str] = field(default_factory=list)   # empty = all extracted groups
    max_rows: int = 25


@workflow.defn
class ChunkGateWorkflow:
    def __init__(self) -> None:
        self.s: dict = {"phase": "starting", "report": None, "started_at": None}

    @workflow.query
    def state(self) -> dict:
        return self.s

    @workflow.run
    async def run(self, p: ChunkGateParams) -> dict:
        self.s["started_at"] = workflow.now().isoformat()
        self.s["phase"] = "auditing & chunking tables"
        self.s["report"] = await workflow.execute_activity(
            chunk_gate_groups,
            args=[p.groups, p.max_rows],
            start_to_close_timeout=timedelta(minutes=15),
            retry_policy=RetryPolicy(maximum_attempts=1),
        )
        self.s["phase"] = "done"
        return self.s


@dataclass
class Tier1EvalParams:
    with_pymupdf: bool = True


@workflow.defn
class Tier1EvalWorkflow:
    def __init__(self) -> None:
        self.s: dict = {"phase": "starting", "report": None, "started_at": None}

    @workflow.query
    def state(self) -> dict:
        return self.s

    @workflow.run
    async def run(self, p: Tier1EvalParams) -> dict:
        self.s["started_at"] = workflow.now().isoformat()
        self.s["phase"] = "building Tier-1 index & running evals"
        self.s["report"] = await workflow.execute_activity(
            tier1_eval_activity,
            args=[p.with_pymupdf],
            start_to_close_timeout=timedelta(minutes=20),
            retry_policy=RetryPolicy(maximum_attempts=1),
        )
        self.s["phase"] = "done"
        return self.s


@dataclass
class BothScoreParams:
    groups: list[str] = field(default_factory=lambda: ["01", "02", "03"])
    sample: int = 100               # PDFs to score
    seed: int = 7                   # same seed + same groups = same sample
    max_pages: int = 40             # skip long PDFs: Docling runs on every page here
    force: bool = False             # re-extract PDFs that already have output (new code / config)
    redo_all: bool = False          # instead of sampling: re-extract EVERY scored PDF with the current code (keeps their review gates)
    per_group: int = 0              # > 0: stratified, at most this many PDFs from each group (sample stays the overall cap)
    min_pages: int = 1              # skip PDFs shorter than this
    redo_untimed: bool = False      # instead of sampling: re-extract the scored PDFs that have no per-page timing (older code)


@workflow.defn
class BothScoreWorkflow:
    """Run PyMuPDF and Docling on a random sample of NON-duplicate PDFs, score how well they agree, and gate every PDF for review.
    Duplicates (duplicate-groups.csv non-canonical copies, near-duplicate members) and already-scored PDFs are never picked.
    Rows land in table-extraction/both-engine-scores.json with gate = pending_review; the Table Review page shows them.
    Workflow id: united-both-score-<ts>.  Task queue: united-tables."""

    def __init__(self) -> None:
        self.s = {"phase": "starting", "engine": "", "total": 0, "done": 0, "failed": 0, "failures": [], "sample": None,
                  "summary": None, "started_at": None}

    @workflow.query
    def state(self) -> dict:
        return self.s

    @workflow.run
    async def run(self, p: BothScoreParams) -> dict:
        s = self.s
        s["started_at"] = workflow.now().isoformat()
        s["phase"] = "picking sample"
        pick = await workflow.execute_activity(pick_score_sample, args=[p.groups, p.sample, p.seed, p.max_pages, p.redo_untimed, p.redo_all, p.per_group, p.min_pages],
                                               start_to_close_timeout=timedelta(minutes=15))
        tasks = pick["tasks"]
        s["sample"] = {k: v for k, v in pick.items() if k != "tasks"} | {"picked": len(tasks)}
        for eng in ("pymupdf", "docling"):
            s.update(phase=f"extracting ({eng})", engine=eng, total=len(tasks), done=0)
            sem = asyncio.Semaphore(PARALLEL[eng])

            async def one(t: dict) -> None:
                async with sem:
                    try:
                        await workflow.execute_activity(extract_pdf, args=[eng, t, p.force or bool(t.get("redo")), False],
                                                        start_to_close_timeout=max(TIMEOUT[eng], timedelta(seconds=t.get("timeout_s", 0) + 120)),
                                                        retry_policy=RetryPolicy(maximum_attempts=2))
                    except Exception as e:  # noqa: BLE001 - failed twice: count it, score what exists
                        s["failed"] += 1
                        if len(s["failures"]) < 20:
                            s["failures"].append({"pdf": f"{t['group']}/{t['document_id']}", "engine": eng, "error": str(e)[:200]})
                    s["done"] += 1
            await asyncio.gather(*(one(t) for t in tasks))
        s["phase"] = "scoring + gating for review"
        run_id = workflow.info().workflow_id
        s["summary"] = await workflow.execute_activity(score_both_engines, args=[tasks, run_id], start_to_close_timeout=timedelta(minutes=15))
        s["phase"] = "done"
        return s
