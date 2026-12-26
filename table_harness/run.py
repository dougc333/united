"""Runs the page loop over a list of pages.

    python run.py PAGES.csv RUN [--live] [--at-once 4] [--stop-at 0.80] [--no-agent]

PAGES.csv has the columns pdf, page, document, folder, readings_done, with paths from the root of the repository: folder holds the blocks.json to begin with, readings_done is how many whole-page
readings that version had already. Everything is written to runs/RUN: records.jsonl (one line a finished page), pages/, replies/ and ledger.jsonl.
Without --live no model is called and only saved replies are used. A stopped run goes on where it was: finished pages are skipped, saved replies are used again.
"""
import argparse
import csv
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from table_harness.agent.session import run_page
from table_harness.llm import Cached, NotLive, Plan, PlanUsed
from table_harness.page_html import page_html
from table_harness.pictures import PdfPage
from table_harness.pipelines import check_spec
from table_harness.types import HarnessConfig

HOME = Path(__file__).resolve().parent


def prompts():
    """config.json, with the model names from models.json. Without that file nothing can be asked, but the tests run."""
    p, f = json.loads((HOME / "config.json").read_text()), HOME / "models.json"
    names = json.loads(f.read_text()) if f.exists() else {}
    return {k: {**p[k], "model": names.get(k, "")} for k in ("reader", "judge", "agent")}


def records(run):
    """Finished pages. A last line cut off by a crash is ignored; that page runs again."""
    out, f = {}, Path(run) / "records.jsonl"
    for line in f.read_text().splitlines() if f.exists() else []:
        try:
            r = json.loads(line)
            out[r["page_id"]] = r
        except (ValueError, KeyError):
            pass
    return out


def write(path, text):
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="utf-8")
    part.replace(path)


def run_pages(rows, run, models, prompts, specs, config, at_once=1, open_page=PdfPage):
    """models: {"reader": lm or None, "judge": ..., "agent": ...}. Returns (records, why it stopped or '')."""
    run = Path(run)
    (run / "pages").mkdir(parents=True, exist_ok=True)
    done, lock, stopped = records(run), threading.Lock(), []

    def one(row):
        pid = f"{row['document']}:{row['page']}"
        if pid in done or stopped:
            return
        try:
            page = open_page(HOME.parent / row["pdf"], int(row["page"]))
            blocks = json.loads(((HOME.parent / row["folder"]) / "blocks.json").read_text())
            lms = {k: Cached(run / "replies" / f"{row['document']}-{row['page']}", prompts[k]["model"], models[k]) for k in ("reader", "judge", "agent")}
            r = run_page(pid, page, blocks, specs, prompts, config, lms["reader"], lms["judge"], lms["agent"], int(row.get("readings_done") or 0), row["document"], int(row["page"]))
        except (NotLive, PlanUsed) as e:  # not finished: no record, so it goes on in the next run
            stopped.append(f"{type(e).__name__}: {e}")
            return
        except Exception as e:  # noqa: BLE001  a page that fails is reported, not lost and not passed
            with lock, open(run / "failed.jsonl", "a") as f:
                f.write(json.dumps({"page_id": pid, "why": f"{type(e).__name__}: {e}"[:500]}) + "\n")
            return
        folder = run / "pages" / f"{row['document']}-{int(row['page']):03d}"
        folder.mkdir(exist_ok=True)
        write(folder / "blocks.json", json.dumps(r.blocks, ensure_ascii=False))
        write(folder / "page.html", page_html(r.blocks, row["document"], row["page"]))
        write(folder / "rounds.json", json.dumps({"rounds": [{**x, "issues": [asdict(i) for i in x["issues"]]} for x in r.rounds], "transcript": r.transcript}, ensure_ascii=False))
        line = {"page_id": pid, "status": r.status, "reason": r.reason, "calls": r.calls, "rounds": len(r.rounds), "errors_by_round": [sum(i.open for i in x["issues"]) for x in r.rounds],
                "agent_steps": sum(t["type"] == "tool_call" for t in r.transcript), "open": [asdict(i) for i in r.open_issues], "waiver_candidates": r.waiver_candidates}
        with lock:
            with open(run / "records.jsonl", "a") as f:
                f.write(("" if not f.tell() or (run / "records.jsonl").read_bytes().endswith(b"\n") else "\n") + json.dumps(line, ensure_ascii=False) + "\n")
            done[pid] = line

    with ThreadPoolExecutor(at_once) as pool:
        list(pool.map(one, rows))
    return done, stopped[0] if stopped else ""


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("pages"), a.add_argument("run"), a.add_argument("--live", action="store_true"), a.add_argument("--no-agent", action="store_true")
    a.add_argument("--at-once", type=int, default=4), a.add_argument("--stop-at", type=float, default=0.80)
    a = a.parse_args()
    folder = HOME / "runs" / a.run
    folder.mkdir(parents=True, exist_ok=True)
    prompts = prompts()
    if a.live and not all(p["model"] for p in prompts.values()):
        raise SystemExit("models.json is missing: it names the models for reader, judge and agent")
    plan = Plan(min(a.stop_at, 0.80), folder)
    models = {k: plan.model(prompts[k]["model"]) if a.live else None for k in ("reader", "judge", "agent")}
    rows = list(csv.DictReader(open(a.pages, encoding="utf-8-sig")))
    done, why = run_pages(rows, folder, models, prompts, check_spec.load(HOME / "specs" / "tables"), HarnessConfig(agent_rounds=0 if a.no_agent else 2), a.at_once)
    print(json.dumps({"pages": len(rows), "finished": len(done), "passed": sum(r["status"] == "passed" for r in done.values()), "stopped": why,
                      "calls": len(plan.rows), "five_hour": [plan.first, plan.used], "week": plan.week}, indent=1))
