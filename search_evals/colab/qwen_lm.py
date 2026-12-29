"""An open model behind a vLLM server on the same machine, in the place of ClaudeLM. It gets the same instructions and the same conversation; only the text of its reply goes back into it, not its thinking.

The tool calls are plain text in the reply (provider_search/agent/protocol.py), as for Opus, so vLLM's own tool-call mode is not used.
Settings are those of the model card for thinking mode (Qwen/Qwen3.8-27B-FP8, "Best Practices"). One object for each question: the seed depends only on the question and the turn,
so both search versions start from the same dice."""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request

from provider_search.agent.lm import OutputTruncated

SAMPLING = {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0, "repetition_penalty": 1.0, "max_tokens": 12288, "chat_template_kwargs": {"enable_thinking": True}}


class ServerGone(RuntimeError):
    pass


class QwenLM:
    def __init__(self, url: str, model: str, question: str):
        self.url, self.model, self.question = url.rstrip("/") + "/v1/chat/completions", model, question
        self.spent = {"calls": 0, "in": 0, "cached": 0, "out": 0, "cut off": 0}
        self.thoughts: list[str] = []

    def __call__(self, messages: list[dict]) -> str:
        seed = int(hashlib.sha256(f"{self.question} {self.spent['calls']}".encode()).hexdigest()[:8], 16) >> 1
        body = json.dumps({"model": self.model, "messages": messages, "seed": seed, **SAMPLING}).encode()
        why = ""
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(self.url, body, {"Content-Type": "application/json"}), timeout=1800) as r:
                    return self.read(json.load(r))
            except urllib.error.HTTPError as e:                      # the request itself is wrong, for example too long: asking again doesn't help
                why = f"{e.code}: {e.read()[:300]!r}"
                if e.code < 500:
                    raise RuntimeError(why) from None
            except OSError as e:
                why = str(e)
            time.sleep(5 * (attempt + 1))
        raise ServerGone(why)

    def read(self, d: dict) -> str:
        choice, u = d["choices"][0], d.get("usage") or {}
        m, text = choice["message"], (choice["message"].get("content") or "").strip()
        self.spent["calls"] += 1
        self.spent["in"] += u.get("prompt_tokens") or 0
        self.spent["out"] += u.get("completion_tokens") or 0
        self.spent["cached"] += (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        self.thoughts.append(m.get("reasoning") or m.get("reasoning_content") or "")
        if choice.get("finish_reason") == "length":
            self.spent["cut off"] += 1
            raise OutputTruncated(text)
        return text
