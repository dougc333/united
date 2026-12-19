"""RSI table extraction pipeline: baseline, lesson tests, autonomous harness tuning, and final eval.

    .venv/bin/python pipeline.py baseline
    .venv/bin/python pipeline.py estimate <lesson_id>
    .venv/bin/python pipeline.py lesson <lesson_id>
    .venv/bin/python pipeline.py propose
    .venv/bin/python pipeline.py experiment <exp_id> [--estimate]
    .venv/bin/python pipeline.py final

NOUS_API_KEY is read from the environment and is never stored.
"""

from __future__ import annotations

import base64
import collections
import concurrent.futures
import difflib
import json
import math
import os
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

import pymupdf

import core
from server import DEFAULT_HARNESS, KNOBS, PRICES, exp_changes, usage_totals, valid_changes

URL = "https://inference-api.nousresearch.com/v1/chat/completions"
BUDGET_USD = 5.00
MAX_PROMPT_TRIES = 2
LOG_LOCK = threading.Lock()

TEXT_NOTE = (
    "The page's own text layer follows, with horizontal positions (x, in points) of each text run from "
    "top to bottom (wrapped cells may span adjacent lines). Use its exact spelling for every word, name "
    "and number rather than guessing blurry small print from the image. Use the image to determine table "
    "rows, columns and boundaries, keeping only the table(s) and notes directly below them (omit text "
    "above the table, page numbers and form codes). Keep reasoning brief and output the HTML directly."
)

# Frozen: the improvement loop may not change this text, the allowed settings, the scorer, or the budgets.
PROPOSER_PROMPT = """You tune the settings of a harness that makes a vision model (DeepSeek) copy table pages as HTML.
Below are the current settings, the settings you may change and their allowed values, how the model failed on
24 practice pages (three runs), the changes already tried, and the untried discrete options remaining on the
current harness. Propose either ONE change, or a coupled pair of TWO interacting settings if two failure modes
must be addressed together (for example, adding the text layer while lowering reasoning_effort or enabling
max_corrections to prevent reasoning cutoffs). Use only allowed settings and values, do not repeat a change
already tried on the current harness, and do not raise max_tokens when cutoffs wrote 0 HTML (those are hidden
reasoning loops, not long tables). If you change "prompt", give the whole new instruction text (under 1500
characters) and keep it about copying tables as HTML.
Reply with only JSON:
  single setting: {"knob": "...", "value": ..., "why": "one or two sentences"}
  coupled pair:   {"changes": {"knob1": val1, "knob2": val2}, "why": "one or two sentences"}

CURRENT SETTINGS
%(harness)s

ALLOWED SETTINGS AND VALUES
%(knobs)s

UNTRIED SINGLE-SETTING OPTIONS ON CURRENT HARNESS
%(untried)s

FAILURES ON THE PRACTICE PAGES (72 page-runs)
%(failures)s

CHANGES ALREADY TRIED
%(tried)s
"""


# ------------------------------------------------------------------ model I/O & usage

def _post(body: dict) -> dict:
    request = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['NOUS_API_KEY']}",
            "Content-Type": "application/json",
            "User-Agent": "rsi-pipeline",
        },
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.load(response)


def ask(model: str, prompt: str, image: bytes, harness: dict | None = None) -> tuple[str, dict, str]:
    harness = harness or {}
    body = {
        "model": model,
        "max_tokens": harness.get("max_tokens", 16000),
        "temperature": harness.get("temperature", 0),
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(image).decode()}},
        ]}],
    }
    if harness.get("reasoning_effort", "default") != "default":
        body["reasoning"] = {"effort": harness["reasoning_effort"]}
    reply = _post(body)
    choice = reply["choices"][0]
    return choice["message"].get("content") or "", reply.get("usage") or {}, choice.get("finish_reason")


def ask_text(model: str, prompt: str, max_tokens: int = 6000) -> tuple[str, dict]:
    reply = _post({
        "model": model,
        "max_tokens": max_tokens,
        "temperature": 0,
        "messages": [{"role": "user", "content": prompt}],
    })
    return reply["choices"][0]["message"].get("content") or "", reply.get("usage") or {}


def spent(role: str) -> float:
    log = core.DATA / "usage.jsonl"
    if not log.is_file():
        return 0.0
    rows = (json.loads(line) for line in log.read_text().splitlines())
    return sum(r["cost_usd"] for r in rows if r.get("role", "model") == role)


def record(run_id: str, case_id: str, model: str, usage: dict, role: str = "model") -> float:
    tokens_in = int(usage.get("prompt_tokens") or 0)
    tokens_out = int(usage.get("completion_tokens") or 0)
    price_in, price_out = PRICES[model]
    cost = (tokens_in * price_in + tokens_out * price_out) / 1e6
    with LOG_LOCK, (core.DATA / "usage.jsonl").open("a") as log:
        log.write(json.dumps({
            "kind": "tables", "role": role, "run": run_id, "case": case_id, "model": model,
            "input_tokens": tokens_in, "output_tokens": tokens_out,
            "cost_usd": round(cost, 7), "at": core.now(),
        }) + "\n")
    return cost


# ------------------------------------------------------------------ harness & runner

def current_harness() -> dict:
    return {**DEFAULT_HARNESS, **core.read_json("harness.json", {})}


def current_prompt(extra: str = "", harness: dict | None = None) -> str:
    """Base harness prompt, plus kept lessons, plus an optional trial lesson."""
    harness = harness or current_harness()
    kept = [
        l["text"] for l in core.read_json("lessons.json", [])
        if l.get("status") == "kept" and not l.get("retired_at")
    ]
    lines = kept + ([extra] if extra else [])
    if not lines:
        return harness["prompt"]
    return harness["prompt"] + "\n\nLessons from earlier mistakes:\n" + "\n".join(f"- {t}" for t in lines)


def page_text_block(case: dict) -> str:
    """Extract the PDF's own text layer as top-to-bottom lines of 'x: text' runs."""
    with pymupdf.open(core.DATA / "pdfs" / f"{case['doc']}.pdf") as document:
        runs = core.phrases(document[case["page"] - 1])
    lines: dict[int, list] = collections.defaultdict(list)
    for x, y, text in runs:
        lines[round(y / 3)].append((x, text))
    body = "\n".join(" | ".join(f"{round(x)}: {t}" for x, t in sorted(parts)) for _, parts in sorted(lines.items()))
    return f"{TEXT_NOTE}\n\nTEXT LAYER\n{body}"


def extract_html(text: str) -> str:
    """Strip outer Markdown fences; any extra prose remains and is penalized by the scorer."""
    return re.sub(r"^\s*```(?:html)?\s*|\s*```\s*$", "", text.strip())


def run(label: str, case_ids: list[str], prompt: str | None = None, workers: int = 4,
        harness: dict | None = None) -> dict:
    harness = harness or current_harness()
    model = harness["model"]
    prompt = prompt or current_prompt(harness=harness)
    cases = {c["id"]: c for c in core.read_json("cases.json", {})["cases"]}
    run_id = f"{label}-{time.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:4]}"
    folder = core.DATA / "runs" / run_id
    folder.mkdir(parents=True)

    def one(case_id: str) -> dict:
        if spent("model") >= BUDGET_USD:
            return {"id": case_id, "error": f"budget of ${BUDGET_USD} reached", "passed": False}
        case = cases[case_id]
        image = core.render_page(
            core.DATA / "pdfs" / f"{case['doc']}.pdf", case["page"],
            folder / f"{case_id}.png", harness["dpi"],
        ).read_bytes()
        base_full = prompt + ("\n\n" + page_text_block(case) if harness.get("text_layer") == "words" else "")
        started = time.perf_counter()
        max_retries = int(harness.get("max_corrections", 0))
        total_in = total_out = total_reas = 0
        total_cost = 0.0
        candidate, finish, retries = "", None, 0

        for attempt in range(max_retries + 1):
            if attempt > 0 and spent("model") >= BUDGET_USD:
                break
            call_harness, call_prompt = harness, base_full
            if attempt > 0:
                retries += 1
                # Break hidden reasoning loops on cutoff/incomplete HTML by lowering effort and nudging temperature.
                call_harness = {
                    **harness,
                    "reasoning_effort": "low",
                    "temperature": max(0.2, float(harness.get("temperature", 0))),
                }
                call_prompt = (
                    base_full
                    + "\n\nYour previous attempt was cut off or incomplete before finishing "
                    "the HTML table. Keep reasoning brief and output the complete HTML immediately."
                )
            try:
                text, usage, finish = ask(model, call_prompt, image, call_harness)
            except (urllib.error.URLError, TimeoutError, KeyError) as error:
                detail = error.read().decode(errors="replace")[:300] if hasattr(error, "read") else str(error)
                if attempt == 0:
                    return {"id": case_id, "error": detail, "passed": False}
                break
            total_cost += record(run_id, case_id, model, usage)
            total_in += int(usage.get("prompt_tokens") or 0)
            total_out += int(usage.get("completion_tokens") or 0)
            total_reas += int((usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
            candidate = extract_html(text)
            low_html = candidate.lower()
            if finish != "length" and "<table" in low_html and "</table>" in low_html:
                break

        (folder / f"{case_id}.html").write_text(candidate, encoding="utf-8")
        out = {
            "id": case_id,
            **core.score(case["truth"], candidate),
            "finish": finish,
            "seconds": round(time.perf_counter() - started, 1),
            "input_tokens": total_in,
            "output_tokens": total_out,
            "reasoning_tokens": total_reas or None,
            "cost_usd": round(total_cost, 6),
        }
        if retries:
            out["retries"] = retries
        return out

    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(one, case_ids))
    for result in results:
        print(json.dumps(result), flush=True)
    summary = {
        "run": run_id, "label": label, "model": model, "at": core.now(),
        "harness": {**harness, "prompt": prompt},
        "passed": sum(r["passed"] for r in results), "pages": len(results), "results": results,
    }
    if any("error" not in r for r in results):
        with LOG_LOCK:
            core.write_json("runs.json", core.read_json("runs.json", []) + [summary])
    print(f"{run_id}: {summary['passed']}/{summary['pages']} pages passed; "
          f"table cost so far ${usage_totals()['tables']['cost_usd']:.4f}", flush=True)
    return summary


# ------------------------------------------------------------------ comparison & lessons

def dev_pages() -> list[str]:
    reviews = core.read_json("reviews.json", {})
    return [
        c["id"] for c in core.read_json("cases.json", {})["cases"]
        if c["split"] == "dev" and reviews.get(c["id"], {}).get("status") != "rejected"
    ]


def reference_label() -> str:
    return core.read_json("reference.json", {"label": "baseline"})["label"]


def estimate_dev_cost() -> float:
    runs = [r for r in core.read_json("runs.json", []) if r["label"] == reference_label()][-3:]
    done = [x for r in runs for x in r["results"] if "error" not in x]
    return sum(x.get("cost_usd", 0) for x in done) / max(1, len(done)) * len(dev_pages()) * 3


def compare(reference: list[dict], trial: list[dict], pages: list[str], exclude_cutoffs: bool = True) -> dict:
    """Paired page-by-page comparison of pass rates with a 95% normal interval."""
    def passes(runs: list[dict]) -> dict[str, float]:
        out = {}
        for p in pages:
            valid = [
                x for r in runs for x in r["results"]
                if x["id"] == p and "error" not in x and not (exclude_cutoffs and x.get("finish") == "length")
            ]
            if valid:
                out[p] = sum(x.get("passed", False) for x in valid) / len(valid)
        return out

    before, after = passes(reference), passes(trial)
    left_out = (
        sum(x.get("finish") == "length" for runs in (reference, trial) for r in runs for x in r["results"])
        if exclude_cutoffs else 0
    )
    errors_out = sum("error" in x for runs in (reference, trial) for r in runs for x in r["results"])
    paired = [p for p in pages if p in before and p in after]
    d = [after[p] - before[p] for p in paired]
    if not d:
        return {
            "reference_passes": [r["passed"] for r in reference],
            "trial_passes": [r["passed"] for r in trial],
            "cutoff_runs_left_out": left_out, "errors_left_out": errors_out,
            "pages": 0, "change_per_page": 0.0, "low": 0.0, "high": 0.0,
            "pages_fixed": [], "regressions": [], "verdict": "inconclusive",
        }
    mean = sum(d) / len(d)
    sd = math.sqrt(sum((x - mean) ** 2 for x in d) / (len(d) - 1)) if len(d) > 1 else 0.0
    half = 1.96 * sd / math.sqrt(len(d))
    regressions = [p for p in paired if before[p] == 1 and after[p] <= 1 / 3]
    fixed = [p for p in paired if after[p] - before[p] >= 2 / 3]
    low, high = mean - half, mean + half
    verdict = (
        "kept" if low > 0 and not regressions else
        "rejected" if high < 0 or len(regressions) >= 2 else
        "inconclusive"
    )
    return {
        "reference_passes": [r["passed"] for r in reference],
        "trial_passes": [r["passed"] for r in trial],
        "cutoff_runs_left_out": left_out, "errors_left_out": errors_out,
        "pages": len(paired), "change_per_page": round(mean, 4),
        "low": round(low, 4), "high": round(high, 4),
        "pages_fixed": fixed, "regressions": regressions, "verdict": verdict,
    }


def lesson_test(lesson_id: str, workers: int = 4) -> dict:
    lessons = core.read_json("lessons.json", [])
    lesson = next(l for l in lessons if l["id"] == lesson_id)
    pages = dev_pages()
    label = f"lesson-{lesson_id}"
    prompt = current_prompt(lesson["text"])
    trial = [run(label, pages, prompt=prompt, workers=workers) for _ in range(3)]
    reference = [r for r in core.read_json("runs.json", []) if r["label"] == reference_label()][-3:]
    result = {
        **compare(reference, trial, pages, exclude_cutoffs=True),
        "label": label, "reference": reference_label(), "at": core.now(),
        "cost_usd": round(sum(x.get("cost_usd", 0) for r in trial for x in r["results"] if "error" not in x), 4),
        "truncated": sum(x.get("finish") == "length" for r in trial for x in r["results"]),
    }
    if result["pages"] == 0:
        sys.exit("All trial runs failed with transport errors; leaving lesson untested.")
    lessons = core.read_json("lessons.json", [])
    for item in lessons:
        if item["id"] == lesson_id:
            item["experiment"], item["status"] = result, result["verdict"]
    core.write_json("lessons.json", lessons)
    if result["verdict"] == "kept":
        core.write_json("reference.json", {"label": label})
    print(json.dumps(result, indent=1))
    return result


# ------------------------------------------------------------------ phase 4: autotune

def reasons(x: dict) -> list[str]:
    if x.get("finish") == "length":
        return ["cut off at the output limit, no answer written"]
    out = []
    if x["number_recall"] < 1 or x["number_precision"] < 1:
        out.append("numbers wrong or invented")
    if x["name_accuracy"] < 1:
        out.append("a name not copied exactly")
    if x["row_accuracy"] < 1:
        out.append("rows wrong")
    if x["row_order"] < 1:
        out.append("rows out of order")
    if x["note_recall"] < 0.9:
        out.append("footnotes missing")
    if x["word_recall"] < 0.98 or x["word_precision"] < 0.98:
        out.append("words missing or added")
    return out


def _failure_examples(runs: list[dict], limit: int = 6) -> list[str]:
    """Concrete mismatch examples from saved HTML vs. truth."""
    cases = {c["id"]: c for c in core.read_json("cases.json", {"cases": []})["cases"]}
    examples: collections.Counter = collections.Counter()
    for r in runs:
        run_dir = core.DATA / "runs" / r["run"]
        for x in r["results"]:
            if "error" in x or x.get("passed") or x.get("finish") == "length":
                continue
            html_path = run_dir / f"{x['id']}.html"
            case = cases.get(x["id"])
            if not html_path.is_file() or not case:
                continue
            parser = core.TableParser()
            parser.feed(html_path.read_text(encoding="utf-8"))
            if x.get("name_accuracy", 1) < 1:
                spoken = collections.Counter(tuple(core.tokens(cell)) for row in parser.rows for cell in row)
                names = [
                    tuple(core.tokens(cell))
                    for t in case["truth"]["tables"]
                    for cell in core.name_cells(t["rows"]) if core.tokens(cell)
                ]
                missed = []
                for n in names:
                    if spoken[n] > 0:
                        spoken[n] -= 1
                    else:
                        missed.append(n)
                for mn in missed[:2]:
                    want_s = " ".join(mn)[:60]
                    closest = max(
                        spoken.keys(),
                        key=lambda c: difflib.SequenceMatcher(None, want_s, " ".join(c)[:60]).ratio(),
                        default=(),
                    )
                    examples[f'{x["id"]}: name "{want_s}" -> "{" ".join(closest)[:60]}"'] += 1
            elif x.get("word_precision", 1) < 0.98:
                examples[f'{x["id"]}: extra text outside/above table (word_precision={x["word_precision"]})'] += 1
            elif x.get("note_recall", 1) < 0.9:
                examples[f'{x["id"]}: footnotes missing below table (note_recall={x["note_recall"]})'] += 1
    return [f"{msg} (x{n})" for msg, n in examples.most_common(limit)]


def failure_summary(runs: list[dict]) -> str:
    results = [(r["run"], x) for r in runs for x in r["results"] if "error" not in x]
    causes = collections.Counter(c for _, x in results if not x["passed"] for c in reasons(x))
    ok_tokens = sorted(
        x["output_tokens"] for _, x in results
        if x.get("finish") != "length" and x.get("output_tokens") is not None
    )
    pages = collections.Counter(x["id"] for _, x in results if not x["passed"])
    cutoffs = [(run_id, x) for run_id, x in results if x.get("finish") == "length"]
    empty_cutoffs = 0
    html_toks, reas_toks = [], []

    for run_id, x in results:
        html_path = core.DATA / "runs" / run_id / f"{x['id']}.html"
        html_chars = html_path.stat().st_size if html_path.is_file() else 0
        if x.get("finish") == "length":
            if html_chars < 50:
                empty_cutoffs += 1
        elif x.get("output_tokens") is not None:
            if x.get("reasoning_tokens") is not None:
                reas_toks.append(x["reasoning_tokens"])
                html_toks.append(max(0, x["output_tokens"] - x["reasoning_tokens"]))
            else:
                est_html = html_chars // 4
                html_toks.append(est_html)
                if x["output_tokens"] > est_html:
                    reas_toks.append(x["output_tokens"] - est_html)

    lines = [
        f"passed {sum(x['passed'] for _, x in results)} of {len(results)} page-runs",
        "causes: " + (", ".join(f"{c} x{n}" for c, n in causes.most_common()) or "none"),
        "pages that failed most: " + (", ".join(f"{p} x{n}" for p, n in pages.most_common(6)) or "none"),
    ]
    if cutoffs:
        lines.append(f"cutoffs: {len(cutoffs)} ({empty_cutoffs} wrote 0 HTML chars — stuck in hidden reasoning loop, NOT a long table)")
    if ok_tokens:
        lines.append(
            f"total output tokens on finished runs: median {ok_tokens[len(ok_tokens) // 2]}, "
            f"90th percentile {ok_tokens[int(len(ok_tokens) * 0.9)]}, max {ok_tokens[-1]}"
        )
    if html_toks:
        html_toks.sort()
        lines.append(f"actual HTML tokens on finished runs: median {html_toks[len(html_toks) // 2]}, max {html_toks[-1]}")
    if reas_toks:
        reas_toks.sort()
        lines.append(
            f"hidden reasoning tokens on finished runs: median {reas_toks[len(reas_toks) // 2]}, "
            f"90th percentile {reas_toks[int(len(reas_toks) * 0.9)]}, max {reas_toks[-1]}"
        )
    examples = _failure_examples(runs)
    if examples:
        lines.append("concrete failure examples:\n  " + "\n  ".join(examples))
    return "\n".join(lines)


def _harness_sig(harness: dict) -> dict:
    return {k: harness.get(k, DEFAULT_HARNESS.get(k)) for k in KNOBS}


def _change_key(changes: dict) -> tuple[tuple[str, str], ...]:
    return tuple((k, json.dumps(v, sort_keys=True)) for k, v in sorted(changes.items()))


def _tried_on_harness(experiments: list[dict], harness: dict) -> tuple[set, int]:
    sig = _harness_sig(harness)
    default_sig = _harness_sig(DEFAULT_HARNESS)
    seen, prompt_tries = set(), 0
    for e in experiments:
        if e.get("superseded") or e.get("status") == "refused":
            continue
        base = e.get("base_harness") or default_sig
        if {k: base.get(k, DEFAULT_HARNESS.get(k)) for k in KNOBS} != sig:
            continue
        ch = exp_changes(e)
        if not ch:
            continue
        seen.add(_change_key(ch))
        if list(ch.keys()) == ["prompt"]:
            prompt_tries += 1
    return seen, prompt_tries


def _untried_discrete(harness: dict, seen: set) -> dict:
    out = {}
    for knob, allowed in KNOBS.items():
        if allowed == "text":
            continue
        cur = harness.get(knob, DEFAULT_HARNESS.get(knob))
        remaining = [v for v in allowed if v != cur and _change_key({knob: v}) not in seen]
        if remaining:
            out[knob] = remaining
    return out


def _format_tried(experiments: list[dict]) -> str:
    lines = []
    for e in experiments:
        ch = exp_changes(e)
        if len(ch) > 1:
            desc = ", ".join(f"{k}: {e.get('from', {}).get(k)!r} -> {v!r}" for k, v in ch.items())
        else:
            desc = f"{e['knob']} {e['from']!r} -> {e['value']!r}"
        parts = [f"- {desc}: {e['status']}"]
        if e.get("superseded"):
            parts.append("[superseded after code fix — eligible to retest]")
        if e.get("reason"):
            parts.append(f"({e['reason']})")
        if e.get("experiment"):
            ex = e["experiment"]
            delta = ex.get("change_per_page", 0) * 100
            parts.append(
                f"[passed {ex['trial_passes']} vs {ex['reference_passes']}, "
                f"change {delta:+.1f}%, cutoffs {ex.get('reference_cutoffs', '?')}->{ex.get('cutoffs', '?')}, "
                f"fixed={ex.get('pages_fixed', [])}, regressions={ex.get('regressions', [])}]"
            )
        lines.append(" ".join(parts))
    return "\n".join(lines) or "none"


def propose() -> dict:
    """Ask DeepSeek (text only) for one setting or a coupled pair. Nothing runs until approved."""
    harness = current_harness()
    reference = [r for r in core.read_json("runs.json", []) if r["label"] == reference_label()][-3:]
    experiments = core.read_json("experiments.json", [])
    seen, prompt_tries = _tried_on_harness(experiments, harness)
    untried = _untried_discrete(harness, seen)
    sig = _harness_sig(harness)
    default_sig = _harness_sig(DEFAULT_HARNESS)
    coupled_rejects = sum(
        1 for e in experiments
        if not e.get("superseded") and e.get("status") == "rejected"
        and len(exp_changes(e)) > 1
        and {k: (e.get("base_harness") or default_sig).get(k, DEFAULT_HARNESS.get(k)) for k in KNOBS} == sig
    )
    if not untried and prompt_tries >= MAX_PROMPT_TRIES and coupled_rejects >= 2:
        sys.exit("Autotune plateaued on the current harness. Inspect failures or run `pipeline.py final`.")

    knobs_for_prompt = {k: v for k, v in KNOBS.items() if k != "prompt" or prompt_tries < MAX_PROMPT_TRIES}
    prompt = PROPOSER_PROMPT % {
        "harness": json.dumps({k: v for k, v in harness.items() if k != "model"}, indent=1),
        "knobs": json.dumps(knobs_for_prompt),
        "untried": json.dumps(untried) if untried else "none (consider a coupled pair of 2 interacting knobs)",
        "failures": failure_summary(reference),
        "tried": _format_tried(experiments),
    }
    text, usage = ask_text(harness["model"], prompt)
    record("proposer", "proposal", harness["model"], usage, role="proposer")
    found = re.search(r"\{.*\}", text, flags=re.S)
    exp = {"id": uuid.uuid4().hex[:6], "proposed_at": core.now(), "base_harness": sig, "raw_reply": text[:1500]}

    try:
        parsed = json.loads(found.group(0))
        changes = parsed["changes"] if isinstance(parsed.get("changes"), dict) else {parsed["knob"]: parsed["value"]}
        why = str(parsed.get("why", ""))[:400]
        if len(changes) == 1:
            knob, value = next(iter(changes.items()))
            exp.update(knob=knob, value=value, changes=changes, why=why, **{"from": harness.get(knob)})
        else:
            exp.update(
                knob="+".join(changes.keys()),
                value="+".join(str(v) for v in changes.values()),
                changes=changes, why=why,
                **{"from": {k: harness.get(k) for k in changes}},
            )
        actual_diffs = {k: v for k, v in changes.items() if harness.get(k) != v}
        refusal = None
        if not valid_changes(changes) or len(actual_diffs) != len(changes):
            refusal = "not an allowed setting or value, or no change"
        elif _change_key(changes) in seen:
            refusal = "already tried on the current harness"
        elif list(changes.keys()) == ["prompt"] and prompt_tries >= MAX_PROMPT_TRIES:
            refusal = f"prompt rewrite cap ({MAX_PROMPT_TRIES}) reached on the current harness"
        exp["status"] = "refused" if refusal else "proposed"
        if refusal:
            exp["why"] += f"  [refused: {refusal}]"
    except (AttributeError, ValueError, KeyError, StopIteration):
        exp.update(knob="?", value=None, why="The reply was not usable JSON.", status="refused", **{"from": None})

    core.write_json("experiments.json", experiments + [exp])
    print(json.dumps({k: v for k, v in exp.items() if k != "raw_reply"}, indent=1))
    return exp


def experiment_run(exp_id: str, workers: int = 4) -> dict:
    experiments = core.read_json("experiments.json", [])
    exp = next(e for e in experiments if e["id"] == exp_id)
    changes = exp_changes(exp)
    assert exp["status"] == "proposed" and valid_changes(changes), "only a valid, proposed change can run"
    harness = {**current_harness(), **changes}
    label, pages = f"exp-{exp_id}", dev_pages()
    trial = [run(label, pages, prompt=current_prompt(harness=harness), workers=workers, harness=harness) for _ in range(3)]
    reference = [r for r in core.read_json("runs.json", []) if r["label"] == reference_label()][-3:]
    result = {
        **compare(reference, trial, pages, exclude_cutoffs=False),
        "label": label, "reference": reference_label(), "at": core.now(),
        "cost_usd": round(sum(x.get("cost_usd", 0) for r in trial for x in r["results"] if "error" not in x), 4),
        "cutoffs": sum(x.get("finish") == "length" for r in trial for x in r["results"]),
        "reference_cutoffs": sum(x.get("finish") == "length" for r in reference for x in r["results"]),
    }
    if result["pages"] == 0:
        sys.exit("All trial runs failed with transport errors; leaving experiment proposed.")
    experiments = core.read_json("experiments.json", [])
    for item in experiments:
        if item["id"] == exp_id:
            item["experiment"], item["status"] = result, result["verdict"]
    core.write_json("experiments.json", experiments)
    if result["verdict"] == "kept":
        core.write_json("harness.json", harness)
        core.write_json("reference.json", {"label": label})
    print(json.dumps(result, indent=1))
    return result


def final_test() -> dict:
    """Score the held-out test and shift pages once, comparing original vs. tuned harness."""
    if (core.DATA / "final.json").exists():
        sys.exit("The test and shift pages have already been scored (one-shot evaluation).")
    reviews = core.read_json("reviews.json", {})
    cases = core.read_json("cases.json", {})["cases"]
    pages = [
        c["id"] for c in cases
        if c["split"] in {"test", "shift"} and reviews.get(c["id"], {}).get("status") != "rejected"
    ]
    split = {c["id"]: c["split"] for c in cases}
    out = {"at": core.now(), "pages": len(pages)}
    for name, harness, use_lessons in (("original", {**DEFAULT_HARNESS}, False), ("tuned", current_harness(), True)):
        prompt = current_prompt(harness=harness) if use_lessons else harness["prompt"]
        summary = run(f"final-{name}", pages, prompt=prompt, workers=4, harness=harness)
        part = {}
        for which in ("test", "shift"):
            rows = [x for x in summary["results"] if split[x["id"]] == which]
            part[which] = {
                "passed": sum(x["passed"] for x in rows),
                "pages": len(rows),
                "failed": [x["id"] for x in rows if not x["passed"]],
                "cutoffs": sum(x.get("finish") == "length" for x in rows),
            }
        out[name] = {
            **part,
            "cost_usd": round(sum(x.get("cost_usd", 0) for x in summary["results"] if "error" not in x), 4),
            "harness": {k: v for k, v in harness.items() if k != "prompt"},
            "lessons": use_lessons,
        }
    core.write_json("final.json", out)
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "baseline":
        passes = [run("baseline", dev_pages())["passed"] for _ in range(3)]
        print("passed per run", passes, "spread", max(passes) - min(passes), "median", statistics.median(passes))
    elif command == "estimate":
        print(f"Testing lesson {sys.argv[2]}: {len(dev_pages())} dev pages x 3 runs, about ${estimate_dev_cost():.2f}")
    elif command == "lesson":
        lesson_test(sys.argv[2])
    elif command == "propose":
        propose()
    elif command == "experiment":
        if len(sys.argv) > 3 and sys.argv[3] == "--estimate":
            print(f"Experiment {sys.argv[2]}: {len(dev_pages())} dev pages x 3 runs, about ${estimate_dev_cost():.2f}")
        else:
            experiment_run(sys.argv[2])
    elif command == "final":
        final_test()
    else:
        print(__doc__)
