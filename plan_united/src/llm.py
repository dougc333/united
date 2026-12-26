"""AI calls over HTTP. Every reply is saved, so a rerun is free; every cost is logged; the run stops at the budget.

Cut down from united/united/llm.py, made async so many pages can wait at once.
"""
import asyncio
import base64
import hashlib
import json
import os
import re
import time

import httpx

from config import BUDGET_USD, LLM_KEY_ENV, LLM_URL, LOCAL, OUT, PRICES

CACHE, LEDGER = OUT / "ai/replies", OUT / "ai/costs.jsonl"


class BudgetReached(RuntimeError):
    pass


class AI:
    def __init__(self, at_once=24, budget=BUDGET_USD):
        self.gate = asyncio.Semaphore(at_once)
        self.http = httpx.AsyncClient(timeout=3000 if LOCAL else 150, limits=httpx.Limits(max_connections=at_once))
        self.budget = budget
        CACHE.mkdir(parents=True, exist_ok=True)
        self.spent = sum(json.loads(l)["usd"] for l in LEDGER.open()) if LEDGER.exists() else 0.0

    async def ask(self, model, system, parts, max_tokens=6000):
        """parts: text strings and PNG paths, in order. Returns (parsed JSON, dollars spent now)."""
        content, key = [], hashlib.sha256(f"{model}|{system}|{max_tokens}".encode())
        for p in parts:
            if isinstance(p, str):
                content.append({"type": "text", "text": p})
                key.update(p.encode())
            else:
                data = p.read_bytes()
                key.update(data)
                content.append({"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(data).decode()}})
        saved = CACHE / f"{key.hexdigest()}.json"
        if saved.exists():
            return json.loads(saved.read_text())["reply"], 0.0
        body = {"model": model, "max_tokens": max_tokens, "temperature": 0, "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}]}
        if LOCAL:  # an open model: answer at once, without a thinking part, and only in JSON
            body.update(chat_template_kwargs={"enable_thinking": False}, response_format={"type": "json_object"})
        usd = 0.0
        for attempt in range(3):  # a reply that isn't JSON is asked for again
            if self.spent >= self.budget:
                raise BudgetReached(f"${self.spent:.2f} spent, the limit is ${self.budget:.2f}")
            data = await self._post(body)
            used = data.get("usage") or {}
            price = (0, 0) if LOCAL else PRICES[model]
            cost = used.get("cost") or (used.get("prompt_tokens", 0) * price[0] + used.get("completion_tokens", 0) * price[1]) / 1e6
            usd += cost
            self.spent += cost
            with LEDGER.open("a") as f:
                f.write(json.dumps({"at": round(time.time()), "model": model, "in": used.get("prompt_tokens"), "out": used.get("completion_tokens"), "usd": cost}) + "\n")
            choice = data["choices"][0]
            reply = _json(choice["message"].get("content") or "")
            if reply is not None:
                saved.write_text(json.dumps({"model": model, "usd": usd, "reply": reply}, ensure_ascii=False))
                return reply, usd
            if choice.get("finish_reason") == "length":
                body["max_tokens"] = min(12000 if LOCAL else 32000, body["max_tokens"] * 2)
            body["temperature"] = 0.3
        raise ValueError("the AI did not return JSON")

    async def _post(self, body):
        key = os.environ.get(LLM_KEY_ENV)
        if not key and not LOCAL:
            raise RuntimeError(f"{LLM_KEY_ENV} is not set")
        for attempt in range(7):
            no_credit = False
            try:
                async with self.gate:
                    r = await self.http.post(LLM_URL, json=body, headers={} if LOCAL else {"Authorization": f"Bearer {key}"})
                if r.status_code == 200:
                    data = r.json()
                    if data.get("choices"):
                        return data
                elif r.status_code == 400 and "temperature" in r.text and "temperature" in body:
                    body.pop("temperature")
                    continue
                elif r.status_code == 402:
                    no_credit = True  # may pass: calls under way hold credit back until they end
                elif r.status_code not in (408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529):
                    raise RuntimeError(f"AI error {r.status_code}: {r.text[:300]}")
            except httpx.TransportError:
                pass
            await asyncio.sleep(min(60, 2 ** attempt) + attempt * 0.3)
        if no_credit:
            raise BudgetReached("the Nous account has too little credit left")
        raise RuntimeError("the AI service did not answer after 7 tries")


def _json(text):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    a, b = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[a:b + 1], strict=False) if a >= 0 else None
    except json.JSONDecodeError:
        return None
