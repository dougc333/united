"""Cached, ledgered, and budget-capped LM / VLM wrapper (adapted from CS329Z `llm.py`).

Provides one primitive (`LMCallable`: `list[Message] -> str`) plus `image_message()` for VLM calls:
  * Disk cache under `.lm_cache/` keyed on `(model, settings, messages_sha256)`. Re-runs cost $0.
  * Append-only `.lm_cache/ledger.jsonl` cost ledger (`bin/py -m united.llm` prints spend by model & tag).
  * Hard `UNITED_BUDGET_USD` circuit breaker (`BudgetExceeded` raised before reaching the network).
  * `OutputTruncated` raised when `finish_reason == "length"` (carries `.text` produced so far).
  * `ScriptedLM` drop-in fake for $0 deterministic unit tests.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
Message = dict

DEFAULT_MODELS = {
    "default": "deepseek/deepseek-chat",
    "vision": "qwen/qwen2.5-vl-72b-instruct",
    "teacher": "google/gemini-2.5-pro",
}

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"

# USD per 1M tokens: (input, cached_input, output)
PRICES: dict[str, tuple[float, float, float]] = {
    "deepseek-chat": (0.27, 0.07, 1.10),
    "deepseek-v3.2": (0.27, 0.07, 1.10),
    "qwen2.5-vl-72b-instruct": (0.40, 0.40, 0.40),
    "gemini-2.5-flash": (0.30, 0.075, 2.50),
    "gemini-2.5-pro": (1.25, 0.31, 10.00),
    "gpt-4.1": (2.00, 0.50, 8.00),
    "gpt-4.1-mini": (0.40, 0.10, 1.60),
    "claude-sonnet-4.5": (3.00, 0.30, 15.00),
}

_LEDGER_LOCK = threading.Lock()


class BudgetExceeded(RuntimeError):
    """Raised instead of calling the provider once UNITED_BUDGET_USD is reached."""


class ScriptExhausted(RuntimeError):
    """Raised when ScriptedLM is called more times than its script allows."""


class OutputTruncated(RuntimeError):
    """Raised when generation stops at max_tokens (carries partial `.text`)."""

    def __init__(self, text: str, *, model: str, max_tokens: int, output_tokens: int = 0):
        self.text = text
        self.model = model
        self.max_tokens = max_tokens
        self.output_tokens = output_tokens
        super().__init__(
            f"{model} truncated at max_tokens={max_tokens} ({len(text)} chars, {output_tokens} output tokens)"
        )


def image_message(prompt: str, png_bytes: bytes, role: str = "user") -> Message:
    """Build an OpenAI-compatible multimodal message carrying an inline PNG."""
    b64 = base64.b64encode(png_bytes).decode("ascii")
    return {
        "role": role,
        "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
        ],
    }


def resolve_model(role_or_model: str | None = None) -> str:
    name = role_or_model or "default"
    if name in DEFAULT_MODELS:
        return os.environ.get(f"UNITED_{name.upper()}_MODEL", DEFAULT_MODELS[name])
    return name


def cost_usd(model: str, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    short = model.rsplit("/", 1)[-1]
    p_in, p_cached, p_out = PRICES.get(short, (1.00, 0.25, 4.00))
    fresh = max(input_tokens - cached_tokens, 0)
    return (fresh * p_in + cached_tokens * p_cached + output_tokens * p_out) / 1_000_000


def cache_dir() -> Path:
    return Path(os.environ.get("UNITED_CACHE_DIR", REPO_ROOT / ".lm_cache"))


def ledger_total_usd(cdir: Path | None = None) -> float:
    ledger = (cdir or cache_dir()) / "ledger.jsonl"
    if not ledger.is_file():
        return 0.0
    total = 0.0
    for line in ledger.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                total += float(json.loads(line).get("cost_usd", 0.0))
            except Exception:
                pass
    return total


def _cache_key(model: str, temperature: float, max_tokens: int, messages: Sequence[Message]) -> str:
    h = hashlib.sha256()
    h.update(json.dumps({"m": model, "t": temperature, "max": max_tokens}, sort_keys=True).encode("utf-8"))
    h.update(json.dumps(list(messages), sort_keys=True).encode("utf-8"))
    return h.hexdigest()


class LM:
    """Live OpenAI-compatible LM/VLM client with disk cache, ledger, and budget stop."""

    def __init__(
        self,
        role_or_model: str | None = None,
        *,
        tag: str = "default",
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> None:
        self.model = resolve_model(role_or_model)
        self.tag = tag
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._calls = 0
        self._cached_calls = 0
        self._cost = 0.0

    def usage(self) -> dict[str, Any]:
        return {
            "calls": self._calls,
            "cached_calls": self._cached_calls,
            "cost_usd": round(self._cost, 6),
        }

    def __call__(self, messages: list[Message]) -> str:
        self._calls += 1
        cdir = cache_dir()
        cdir.mkdir(parents=True, exist_ok=True)
        key = _cache_key(self.model, self.temperature, self.max_tokens, messages)
        cache_file = cdir / "replies" / key[:2] / f"{key}.json"

        if cache_file.is_file():
            self._cached_calls += 1
            return str(json.loads(cache_file.read_text(encoding="utf-8"))["text"])

        budget_raw = os.environ.get("UNITED_BUDGET_USD")
        if budget_raw is not None:
            cap = float(budget_raw)
            spent = ledger_total_usd(cdir)
            if spent >= cap:
                raise BudgetExceeded(f"Spent ${spent:.4f} >= UNITED_BUDGET_USD=${cap:.4f}")

        api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY") or ""
        if not api_key:
            raise RuntimeError("Missing OPENROUTER_API_KEY or OPENAI_API_KEY for uncached LM call")

        base_url = os.environ.get("UNITED_LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
        payload = json.dumps(
            {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        elapsed = round(time.time() - t0, 3)

        choice = (body.get("choices") or [{}])[0]
        text = str((choice.get("message") or {}).get("content") or "")
        finish = str(choice.get("finish_reason") or "")
        u = body.get("usage") or {}
        in_tok = int(u.get("prompt_tokens") or 0)
        cached_tok = int((u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        out_tok = int(u.get("completion_tokens") or 0)
        call_cost = float(u.get("cost")) if u.get("cost") is not None else cost_usd(self.model, in_tok, cached_tok, out_tok)
        self._cost += call_cost

        entry = {
            "ts": round(time.time(), 3),
            "tag": self.tag,
            "model": self.model,
            "input_tokens": in_tok,
            "cached_tokens": cached_tok,
            "output_tokens": out_tok,
            "cost_usd": round(call_cost, 6),
            "seconds": elapsed,
            "finish_reason": finish,
        }
        with _LEDGER_LOCK:
            with (cdir / "ledger.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")

        if finish == "length":
            raise OutputTruncated(text, model=self.model, max_tokens=self.max_tokens, output_tokens=out_tok)

        cache_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"text": text, "model": self.model}), encoding="utf-8")
        os.replace(tmp, cache_file)
        return text


class ScriptedLM:
    """Deterministic test stand-in for LM: replays fixed replies or OutputTruncated exceptions."""

    def __init__(self, replies: Sequence[str | Exception]) -> None:
        self._replies = list(replies)
        self.calls: list[list[Message]] = []

    def __call__(self, messages: list[Message]) -> str:
        self.calls.append(messages)
        if not self._replies:
            raise ScriptExhausted(f"ScriptedLM exhausted after {len(self.calls) - 1} calls")
        item = self._replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _print_ledger_summary() -> None:
    cdir = cache_dir()
    ledger = cdir / "ledger.jsonl"
    if not ledger.is_file():
        print(f"No ledger entries yet ({ledger}). Total spent: $0.0000")
        return
    by_tag: dict[str, list[float]] = {}
    total = 0.0
    for line in ledger.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        c = float(row.get("cost_usd", 0.0))
        tag = str(row.get("tag", "default"))
        total += c
        slot = by_tag.setdefault(tag, [0, 0.0])
        slot[0] += 1
        slot[1] += c
    print(f"Ledger: {ledger} (total=${total:.4f})")
    for tag, (cnt, usd) in sorted(by_tag.items(), key=lambda kv: -kv[1][1]):
        print(f"  {tag:24s}  {int(cnt):5d} calls   ${usd:.4f}")


if __name__ == "__main__":
    _print_ledger_summary()
