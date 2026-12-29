"""Temporal workflow `search_climb`: the hill climbing of the search on the large practice set. No model, no cost.

    measure the starting version -> every change alone on top of it -> the best one that passes the rule (provider_search/evals/big.py) is kept
    -> the others again on top of the new version -> until none passes -> ledger, results/large.json and one short summary

Each version and batch of questions is one activity, and its result is stored, so a restart repeats nothing.

    bin/py search_evals/temporal_check.py                    the worker (own queue: united-search-evals)
    bin/py search_evals/temporal_check.py climb <plan.json>  {"base": settings, "tries": [[name, change, expected gain]], "compared": {name: settings}}; returns at once
    bin/py search_evals/temporal_check.py wait <id>          waits for the end and prints the summary
Needs the local Temporal server (temporal-server/start.sh, 127.0.0.1:7243). A model run could use the same steps, with one stored answer per question, but it needs a yes each time and isn't built in."""
from __future__ import annotations

import asyncio
import json
import multiprocessing as mp
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temporalio import activity, workflow  # noqa: E402
from temporalio.client import Client  # noqa: E402
from temporalio.common import RetryPolicy  # noqa: E402
from temporalio.worker import SharedStateManager, UnsandboxedWorkflowRunner, Worker  # noqa: E402

with workflow.unsafe.imports_passed_through():
    from provider_search import ledger
    from provider_search.data import HOME, index_path
    from provider_search.evals import big
    from provider_search.pipelines.search import CONFIG, Settings

QUEUE, ADDRESS, PARALLEL = "united-search-evals", "127.0.0.1:7243", 7
OUT = HOME / "results/large.json"


@activity.defn
def check_measure(settings: dict, batch: str) -> dict:
    last = [0.0]

    def beat(n):
        if time.time() - last[0] > 5:
            last[0] = time.time()
            activity.heartbeat(n)
    return big.measure(settings, batch, beat)


def short() -> str:
    """The summary: a few lines."""
    o = json.loads(OUT.read_text())
    f = lambda m: f"{100 * m[0]:+.1f} [{100 * m[1]:+.1f}, {100 * m[2]:+.1f}]"  # noqa: E731
    lines = [f"{name:7} " + " | ".join(f"{form} {s} {100 * x[form][s]['score'][0]:.1f}% [{100 * x[form][s]['score'][1]:.1f}, {100 * x[form][s]['score'][2]:.1f}]" for form in big.FORMS for s in big.SIDES) for name, x in o["scores"].items()]
    for t in o["tries"]:
        lines.append(f"{t['decision']:8} {t['what']:38}" + " | ".join(f"{form} {s} {f(t['result'][form][s]['gain'])}" for form in big.FORMS for s in big.SIDES) + f"  {t['result']['why'][:300]}")
    return "\n".join([*lines, f"n = {o['n']} in each group and form", json.dumps(o["settings"])])


@activity.defn
def climb_start(base: dict, tries: list) -> dict:
    """The plan goes into the ledger before anything is measured."""
    base = Settings.of(base).dict()
    entry = ledger.add(HOME / "results/ledger.jsonl", {"line": "plan", "track": "large check", "kind": "climb", "name": "One change at a time on the large practice set", "data": index_path().stem, "code": big.code(), "questions_hash": big.sha(big.FILE.read_bytes()),
                       "settings": base, "tries": [t[0] for t in tries], "expected": " | ".join(f"{t[0]}: {t[2]}" for t in tries), "rule": big.__doc__.split("The rule: ")[1]})
    return {"run": entry["run"], "base": base, "batches": list(big.batches())}


@activity.defn
def climb_judge(run: int, round_: int, base: dict, tries: list) -> dict:
    """Every change against the version in use. The best one that passes is kept; the others are tried again on top of it."""
    old, got = big.scores(base), []
    for name, change, _ in tries:
        c = big.compare(old, big.scores(Settings.of(base | change).dict()))
        got.append({"round": round_, "what": name, "change": change, "result": c, "decision": "passes" if c["stays"] else "dropped"})
    gain = lambda g: sum(g["result"][f][s]["gain"][0] for f in big.FORMS for s in big.SIDES)  # noqa: E731
    best = max((g for g in got if g["result"]["stays"]), key=gain, default=None)
    if best:
        best["decision"] = "kept"
    for g in got:
        ledger.add(HOME / "results/ledger.jsonl", {"run": run, "line": "try", "track": "large check", "round": round_, "name": g["what"], "change": g["change"], "from": base, "decision": g["decision"], "why": g["result"]["why"],
                   "practice evidence": f"questions/large.json, {2 * len(big.ids_of('tune'))} questions in two forms", "gains": {f: {s: g["result"][f][s]["gain"] for s in big.SIDES} for f in big.FORMS}})
    return {"tries": got, "kept": best["what"] if best else None, "base": Settings.of(base | best["change"]).dict() if best else base}


@activity.defn
def climb_finish(run: int, versions: dict, tries: list, settings: dict) -> dict:
    out = {"run": run, "data": index_path().stem, "n": len(big.ids_of("tune")), "rule": big.__doc__.split("The rule: ")[1], "scores": {k: big.summary(v) for k, v in versions.items()} | {"kept": big.summary(settings)}, "tries": tries, "settings": settings}
    OUT.write_text(json.dumps(out, indent=1))
    CONFIG.write_text(json.dumps({"run": run, "settings": settings}, indent=1) + "\n")
    ledger.add(HOME / "results/ledger.jsonl", {"run": run, "line": "result", "track": "large check", "kind": "climb", "name": "One change at a time on the large practice set", "settings": settings, "scores": out["scores"], "decision": "kept"})
    return {"kept": [t["what"] for t in tries if t["decision"] == "kept"]}


class Steps:
    def __init__(self) -> None:
        self.s = {"phase": "starting", "done": 0, "all": 0}

    @workflow.query
    def state(self) -> dict:
        return self.s

    async def step(self, fn, *args, minutes: int = 60):
        return await workflow.execute_activity(fn, args=list(args), start_to_close_timeout=timedelta(minutes=minutes), heartbeat_timeout=timedelta(minutes=5) if fn is check_measure else None, retry_policy=RetryPolicy(maximum_attempts=3))

    async def measure(self, versions: list[dict], batches: list[str]) -> None:
        sem = asyncio.Semaphore(PARALLEL)
        self.s["all"] += len(versions) * len(batches)

        async def one(settings: dict, batch: str) -> None:
            async with sem:
                await self.step(check_measure, settings, batch, minutes=120)
                self.s["done"] += 1
        await asyncio.gather(*(one(s, b) for s in versions for b in batches))


@workflow.defn(name="search_climb")
class SearchClimb(Steps):
    """base: the settings to start from. tries: [name, change, expected gain]. compared: versions that are only measured, for the summary."""
    @workflow.run
    async def run(self, base: dict, tries: list, compared: dict) -> dict:
        plan = await self.step(climb_start, base, tries)
        base, batches, told, left, n = plan["base"], plan["batches"], [], tries, 0
        await self.measure([base, *compared.values()], batches)
        while left:
            n += 1
            self.s["phase"] = f"round {n}"
            await self.measure([base | t[1] for t in left], batches)
            got = await self.step(climb_judge, plan["run"], n, base, left)
            told += got["tries"]
            if not got["kept"]:
                break
            hopeless = {g["what"] for g in got["tries"] if all(g["result"][f][s]["gain"][0] < -0.03 or not g["result"][f][s]["kinds"] for f in ("asked", "keywords") for s in ("tune", "check"))}
            base, left = got["base"], [t for t in left if t[0] != got["kept"] and t[0] not in hopeless]       # much worse, or without any effect: not again
        await self.measure([base], batches)
        out = await self.step(climb_finish, plan["run"], compared, told, base)
        self.s["phase"] = "done"
        return out


async def main(args: list[str]) -> None:
    client = await Client.connect(ADDRESS)
    if len(args) == 2 and args[0] == "climb":                  # a JSON file: {"base": {}, "tries": [[name, change, expected]], "compared": {}}
        f = json.loads(Path(args[1]).read_text())
        h = await client.start_workflow(SearchClimb.run, args=[f["base"], f["tries"], f["compared"]], id=f"search_climb-{int(time.time())}", task_queue=QUEUE)
        print(h.id)
    elif len(args) == 2 and args[0] == "wait":
        await client.get_workflow_handle(args[1]).result()
        print(short())
    elif not args:
        with ProcessPoolExecutor(PARALLEL) as pool:
            print(f"worker on {QUEUE}", flush=True)
            await Worker(client, task_queue=QUEUE, workflows=[SearchClimb], activities=[climb_start, check_measure, climb_judge, climb_finish], activity_executor=pool, max_concurrent_activities=PARALLEL, workflow_runner=UnsandboxedWorkflowRunner(),
                         shared_state_manager=SharedStateManager.create_from_multiprocessing(mp.Manager())).run()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
