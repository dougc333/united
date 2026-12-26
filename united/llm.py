"""Cached, ledgered, and budget-capped LM / VLM wrapper (adapted from CS329Z `llm.py`).

Gives `united/pipelines/` one primitive (`LMCallable`: `Sequence[Message] -> str`) plus `image_message()`:

* Disk cache under `.lm_cache/replies/` keyed on `(model, temperature, max_tokens, effort, salt, messages)`.
  Re-running unchanged code costs $0.
* Append-only cost ledger at `.lm_cache/ledger.jsonl`.
  `bin/py -m united.llm` prints a tabular spending report by model and by tag.
* Budget circuit breaker: if `UNITED_BUDGET_USD` is set, raises `BudgetExceeded` before calling the provider
  once `total_spend() >= float(UNITED_BUDGET_USD)` (cached replies still serve for free).
* Truncation handling: when `finish_reason == "length"`, records cost in `ledger.jsonl`, does NOT cache, and
  raises `OutputTruncated` carrying `.text`, `.output_tokens`, and `.reasoning_tokens`.
* `ScriptedLM`: deterministic $0 test fake that replays strings, callables, or exceptions without touching the network.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
Message = dict  # {"role": "system" | "user" | "assistant", "content": str | list[dict]}

DEFAULT_MODELS = {
    "default": "deepseek/deepseek-chat",
    "grading": "deepseek/deepseek-chat",
    "vision": "qwen/qwen2.5-vl-72b-instruct",
    "teacher": "google/gemini-2.5-pro",
    "judge": "google/gemini-2.5-flash",
}

OPENROUTER_URL = "https://openrouter.ai/api/v1"
DEFAULT_REASONING_EFFORT = "low"
VALID_ROLES = ("system", "user", "assistant")

# USD per 1M tokens: (input, cached_input, output), keyed by short model name without provider prefix.
PRICES: dict[str, tuple[float, float, float]] = {
    "Qwen3-32B": (0.0, 0.0, 0.0),
    "deepseek-chat": (0.27, 0.07, 1.10),
    "deepseek-v3.2": (0.27, 0.07, 1.10),
    "deepseek-r1": (0.55, 0.14, 2.19),
    "qwen2.5-vl-72b-instruct": (0.40, 0.40, 0.40),
    "qwen2.5-vl-32b-instruct": (0.20, 0.20, 0.20),
    "gemini-2.5-flash": (0.30, 0.075, 2.50),
    "gemini-2.5-pro": (1.25, 0.31, 10.00),
    "gpt-4.1": (2.00, 0.50, 8.00),
    "gpt-4.1-mini": (0.40, 0.10, 1.60),
    "gpt-4.1-nano": (0.10, 0.025, 0.40),
    "gpt-4o-mini": (0.15, 0.075, 0.60),
    "gpt-5-mini": (0.25, 0.025, 2.00),
    "gpt-5.4": (2.50, 0.25, 15.00),
    "gpt-5.4-mini": (0.75, 0.075, 4.50),
    "claude-sonnet-4.5": (3.00, 0.30, 15.00),
}

_LEDGER_LOCK = threading.Lock()
_NO_TEMPERATURE: set[str] = set()
_NO_EFFORT: set[str] = set()


class BudgetExceeded(RuntimeError):
    """Raised instead of calling the provider once UNITED_BUDGET_USD is reached."""


class ScriptExhausted(RuntimeError):
    """Raised when ScriptedLM is called more times than its script allows."""


class OutputTruncated(RuntimeError):
    """Raised when generation stops at max_tokens (charged & logged, never cached)."""

    def __init__(
        self,
        text: str,
        *,
        model: str,
        max_tokens: int,
        output_tokens: int = 0,
        reasoning_tokens: int = 0,
    ) -> None:
        self.text = text
        self.model = model
        self.max_tokens = max_tokens
        self.output_tokens = output_tokens
        self.reasoning_tokens = reasoning_tokens
        shown = f"{len(text)} characters of text" if text else "no visible text"
        super().__init__(
            f"{model} stopped at max_tokens={max_tokens} with {shown} "
            f"({output_tokens} output tokens, {reasoning_tokens} hidden reasoning)."
        )


def image_message(prompt: str, png_bytes: bytes, role: str = "user") -> Message:
    """Build an OpenAI-compatible multimodal message carrying an inline base64 PNG."""
    b64 = base64.b64encode(png_bytes).decode("ascii")
    return {
        "role": role,
        "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
        ],
    }


def _load_env() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(REPO_ROOT / ".env")


def resolve_model(role_or_model: str | None = None) -> str:
    name = role_or_model or "default"
    if name in DEFAULT_MODELS:
        return os.environ.get(f"UNITED_{name.upper()}_MODEL", DEFAULT_MODELS[name])
    return name


def _price(model: str) -> tuple[float, float, float]:
    short = model.rsplit("/", 1)[-1]
    best: tuple[str, tuple[float, float, float]] | None = None
    for prefix, price in PRICES.items():
        if short == prefix or short.startswith(prefix + "-20"):
            if best is None or len(prefix) > len(best[0]):
                best = (prefix, price)
    if best is not None:
        return best[1]
    if os.environ.get("UNITED_ALLOW_UNKNOWN_PRICE") == "1":
        return (1.00, 0.25, 4.00)
    raise KeyError(f"No price on file for model {short!r}. Add it to PRICES in united/llm.py.")


def cost_usd(model: str, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    p_in, p_cached, p_out = _price(model)
    fresh = max(input_tokens - cached_tokens, 0)
    return (fresh * p_in + cached_tokens * p_cached + output_tokens * p_out) / 1_000_000


def cache_dir() -> Path:
    return Path(os.environ.get("UNITED_CACHE_DIR", REPO_ROOT / ".lm_cache"))


def read_ledger(cdir: Path | None = None) -> list[dict[str, Any]]:
    path = (cdir or cache_dir()) / "ledger.jsonl"
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def total_spend(cdir: Path | None = None) -> float:
    return sum(float(row.get("cost_usd", 0.0)) for row in read_ledger(cdir))


def ledger_total_usd(cdir: Path | None = None) -> float:
    return total_spend(cdir)


def _append_ledger(row: dict[str, Any], cdir: Path | None = None) -> None:
    path = (cdir or cache_dir()) / "ledger.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LEDGER_LOCK:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")


def _validate_messages(messages: Sequence[Message]) -> None:
    if not isinstance(messages, (list, tuple)) or not messages:
        raise ValueError("messages must be a non-empty list of {'role', 'content'} dicts")
    for m in messages:
        if not isinstance(m, dict) or set(m) != {"role", "content"}:
            raise ValueError(f"each message must have keys {{'role', 'content'}}, got {m!r}")
        if m["role"] not in VALID_ROLES:
            raise ValueError(f"role must be one of {VALID_ROLES}, got {m['role']!r}")
        content = m["content"]
        if not isinstance(content, (str, list)):
            raise ValueError("message content must be a str or multimodal content list")


def _cache_key(
    model: str,
    temperature: float,
    max_tokens: int,
    messages: Sequence[Message],
    *,
    effort: str = "",
    salt: str = "",
) -> str:
    blob = json.dumps(
        [model, temperature, max_tokens, effort, salt, list(messages)],
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class LM:
    """Chat / Vision LM wrapper: messages in, string out, with disk cache, ledger, and budget cap."""

    def __init__(
        self,
        model: str | None = None,
        *,
        temperature: float = 0.0,
        max_tokens: int = 4096,
        tag: str | None = None,
        cache: bool = True,
        salt: str = "",
    ) -> None:
        _load_env()
        self.model = resolve_model(model)
        _price(self.model)  # Fail immediately if unknown model price, before any paid call
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.tag = tag
        self.cache = cache
        self.salt = salt
        self.calls = 0
        self.cached_calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cost_usd = 0.0
        self.seconds = 0.0

    def usage(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "calls": self.calls,
            "cached_calls": self.cached_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": round(self.cost_usd, 6),
            "seconds": round(self.seconds, 3),
        }

    def _key(self, messages: list[Message]) -> str:
        effort = os.environ.get("UNITED_REASONING_EFFORT", "")
        return _cache_key(
            self.model,
            self.temperature,
            self.max_tokens,
            messages,
            effort=effort,
            salt=self.salt,
        )

    def _check_budget(self, cdir: Path) -> None:
        cap_raw = os.environ.get("UNITED_BUDGET_USD")
        if cap_raw is None or cap_raw == "":
            return
        cap = float(cap_raw)
        spent = total_spend(cdir)
        if spent >= cap:
            raise BudgetExceeded(
                f"Spent ${spent:.4f} of the ${cap:.4f} cap set by UNITED_BUDGET_USD. "
                "Raise UNITED_BUDGET_USD if you intend to continue."
            )

    def __call__(self, messages: Sequence[Message]) -> str:
        _validate_messages(messages)
        norm_msgs = [{"role": m["role"], "content": m["content"]} for m in messages]
        cdir = cache_dir()
        key = self._key(norm_msgs)
        cache_file = cdir / "replies" / key[:2] / f"{key}.json"
        self.calls += 1

        if self.cache and cache_file.is_file():
            self.cached_calls += 1
            return str(json.loads(cache_file.read_text(encoding="utf-8"))["text"])

        self._check_budget(cdir)
        started = time.time()
        text, u = self._complete(norm_msgs)
        elapsed = time.time() - started

        call_cost = u.get("cost")
        if call_cost is None:
            call_cost = cost_usd(self.model, u["input"], u["cached"], u["output"])

        self.input_tokens += u["input"]
        self.output_tokens += u["output"]
        self.cost_usd += call_cost
        self.seconds += elapsed

        truncated = u.get("finish_reason") == "length"
        _append_ledger(
            {
                "ts": round(started, 3),
                "model": self.model,
                "tag": self.tag or os.environ.get("UNITED_TAG", ""),
                "input_tokens": u["input"],
                "cached_tokens": u["cached"],
                "output_tokens": u["output"],
                "cost_usd": round(call_cost, 6),
                "seconds": round(elapsed, 3),
                "finish_reason": u.get("finish_reason"),
            },
            cdir=cdir,
        )

        if truncated:
            raise OutputTruncated(
                text,
                model=self.model,
                max_tokens=self.max_tokens,
                output_tokens=u["output"],
                reasoning_tokens=u.get("reasoning", 0),
            )

        if self.cache and text.strip():
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = cache_file.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
            tmp.write_text(json.dumps({"text": text, "model": self.model}), encoding="utf-8")
            tmp.replace(cache_file)
        return text

    def _complete(self, messages: list[Message]) -> tuple[str, dict[str, Any]]:
        api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY") or ""
        if not api_key:
            raise RuntimeError("OPENROUTER_API_KEY (or OPENAI_API_KEY) is not set. Add it to .env or environment.")

        base_url = os.environ.get("UNITED_LLM_BASE_URL") or os.environ.get("OPENROUTER_BASE_URL") or OPENROUTER_URL
        url = f"{base_url.rstrip('/')}/chat/completions"

        body_dict: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "usage": {"include": True},
        }
        if self.model not in _NO_TEMPERATURE:
            body_dict["temperature"] = self.temperature
        effort = os.environ.get("UNITED_REASONING_EFFORT", "")
        if effort and self.model not in _NO_EFFORT:
            body_dict["reasoning"] = {"effort": effort}

        resp_json = self._post_with_retries(url, api_key, body_dict)
        choice = (resp_json.get("choices") or [{}])[0]
        text = str((choice.get("message") or {}).get("content") or "")
        finish = choice.get("finish_reason")
        u = resp_json.get("usage") or {}
        in_tok = int(u.get("prompt_tokens") or 0)
        cached_tok = int((u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        out_tok = int(u.get("completion_tokens") or 0)
        reasoning_tok = int((u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
        usage_out: dict[str, Any] = {
            "input": in_tok,
            "cached": cached_tok,
            "output": out_tok,
            "reasoning": reasoning_tok,
            "finish_reason": finish,
        }
        if isinstance(u.get("cost"), (int, float)):
            usage_out["cost"] = float(u["cost"])
        return text, usage_out

    def _post_with_retries(self, url: str, api_key: str, body_dict: dict[str, Any]) -> dict[str, Any]:
        max_attempts = 5
        for attempt in range(1, max_attempts + 1):
            payload = json.dumps(body_dict).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "X-Title": "United Pipelines",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=180) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                err_body = ""
                try:
                    err_body = exc.read().decode("utf-8", errors="replace")
                except Exception:
                    pass
                if exc.code == 400 and "temperature" in err_body.lower() and "temperature" in body_dict:
                    _NO_TEMPERATURE.add(self.model)
                    body_dict.pop("temperature", None)
                    continue
                if exc.code == 400 and "reasoning" in err_body.lower() and "reasoning" in body_dict:
                    _NO_EFFORT.add(self.model)
                    body_dict.pop("reasoning", None)
                    continue
                if exc.code in (429, 500, 502, 503, 504) and attempt < max_attempts:
                    time.sleep(min(2.0 ** (attempt - 1), 16.0))
                    continue
                raise RuntimeError(f"LM HTTP {exc.code} from {url}: {err_body[:400]}") from exc
            except urllib.error.URLError:
                if attempt < max_attempts:
                    time.sleep(min(2.0 ** (attempt - 1), 16.0))
                    continue
                raise
        raise RuntimeError(f"Exhausted retries calling {url}")


class ScriptedLM:
    """Deterministic $0 fake LM for unit tests: replays strings, callables, or exceptions."""

    model = "scripted"

    def __init__(
        self,
        script: Sequence[Any],
        *,
        repeat_last: bool = False,
    ) -> None:
        self.script = list(script)
        self.repeat_last = repeat_last
        self.calls: list[list[Message]] = []
        self.replies: list[str] = []

    def __call__(self, messages: Sequence[Message]) -> str:
        _validate_messages(messages)
        index = len(self.calls)
        self.calls.append(copy.deepcopy(list(messages)))
        if index >= len(self.script):
            if not (self.repeat_last and self.script):
                raise ScriptExhausted(
                    f"ScriptedLM was called {index + 1} times but the script has {len(self.script)} entries."
                )
            index = len(self.script) - 1
        entry = self.script[index]
        if isinstance(entry, Exception):
            raise entry
        if callable(entry):
            reply = str(entry(self.calls[-1]))
        else:
            reply = str(entry)
        self.replies.append(reply)
        return reply

    @property
    def remaining(self) -> int:
        return max(len(self.script) - len(self.calls), 0)

    def usage(self) -> dict[str, Any]:
        return {"model": "scripted", "calls": len(self.calls), "cached_calls": 0, "cost_usd": 0.0}


def spending_report(rows: list[dict[str, Any]] | None = None) -> str:
    rows = read_ledger() if rows is None else rows
    if not rows:
        return f"No LLM calls recorded yet ({cache_dir() / 'ledger.jsonl'}). Total: $0.0000"
    by_model: dict[str, dict[str, Any]] = {}
    by_tag: dict[str, dict[str, Any]] = {}
    for row in rows:
        model = str(row.get("model", "?"))
        short = model.split("-20")[0]
        tag_key = f"{row.get('tag') or '(untagged)'} [{short}]"
        for table, key in ((by_model, model), (by_tag, tag_key)):
            agg = table.setdefault(key, {"calls": 0, "cut": 0, "in": 0, "out": 0, "usd": 0.0, "sec": 0.0})
            agg["calls"] += 1
            agg["cut"] += int(row.get("finish_reason") == "length")
            agg["in"] += int(row.get("input_tokens", 0))
            agg["out"] += int(row.get("output_tokens", 0))
            agg["usd"] += float(row.get("cost_usd", 0.0))
            agg["sec"] += float(row.get("seconds", 0.0))

    lines: list[str] = []
    for title, table in (("By model", by_model), ("By tag and model", by_tag)):
        lines.append(title)
        lines.append(f"  {'name':<64}{'calls':>7}{'cut':>5}{'in tok':>12}{'out tok':>10}{'USD':>10}{'sec':>8}")
        for key, agg in sorted(table.items(), key=lambda kv: -kv[1]["usd"]):
            lines.append(
                f"  {key[-63:]:<64}{agg['calls']:>7}{agg['cut'] or '':>5}{agg['in']:>12}{agg['out']:>10}"
                f"{agg['usd']:>10.4f}{agg['sec']:>8.1f}"
            )
        lines.append("")
    total = sum(float(r.get("cost_usd", 0.0)) for r in rows)
    cut = sum(int(r.get("finish_reason") == "length") for r in rows)
    lines.append(f"Total: {len(rows)} calls, ${total:.4f}" + (f"; {cut} cut off at max_tokens" if cut else ""))
    return "\n".join(lines)


if __name__ == "__main__":
    print(spending_report())
