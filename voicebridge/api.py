"""Local FastAPI adapter from Vocal Bridge AI handoffs to DSPy/DeepSeek."""

from __future__ import annotations

import os
import sys
from collections import defaultdict, deque
from pathlib import Path
from threading import Lock
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field


ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

# Reuse the tested DSPy program without changing the FluidVoice demo.
CHATBOT_DIR = ROOT.parent / "chatbot"
if str(CHATBOT_DIR) not in sys.path:
    sys.path.insert(0, str(CHATBOT_DIR))

from chatbot import DspyChatbot, render_conversation  # noqa: E402


class AgentQuery(BaseModel):
    """HTTP and data-channel handoff payload accepted from Vocal Bridge."""

    model_config = ConfigDict(extra="allow")

    query: str = Field(min_length=1, max_length=50_000)
    turn_id: str | None = None
    source: str | None = None
    session_id: str | None = None
    agent: dict[str, Any] = Field(default_factory=dict)


class AgentAnswer(BaseModel):
    response: str


class ConversationStore:
    """Small in-memory context store, isolated by Vocal Bridge session."""

    def __init__(self, max_messages: int = 24) -> None:
        self._messages: dict[str, deque[dict[str, str]]] = defaultdict(
            lambda: deque(maxlen=max_messages)
        )
        self._lock = Lock()

    def context(self, session_id: str) -> str:
        with self._lock:
            return render_conversation(list(self._messages[session_id]))

    def append(self, session_id: str, role: str, content: str) -> None:
        with self._lock:
            self._messages[session_id].append({"role": role, "content": content})

    def clear(self) -> None:
        with self._lock:
            self._messages.clear()


app = FastAPI(title="United Vocal Bridge DSPy Agent", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8509", "http://localhost:8509", "null"],
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)

conversations = ConversationStore()
_chatbot: DspyChatbot | None = None
_chatbot_lock = Lock()


def get_chatbot() -> DspyChatbot:
    global _chatbot
    with _chatbot_lock:
        if _chatbot is None:
            _chatbot = DspyChatbot()
        return _chatbot


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "mode": "mock" if os.getenv("CHATBOT_MOCK", "0") == "1" else "nous",
    }


@app.post("/vocalbridge/query", response_model=AgentAnswer)
async def query_agent(
    request: AgentQuery,
    bot: DspyChatbot = Depends(get_chatbot),
) -> AgentAnswer:
    session_id = request.session_id or request.turn_id or "local-session"
    conversation = conversations.context(session_id)
    persona = os.getenv("VOICEBRIDGE_PERSONA", "Helpful Assistant")
    answer = await run_in_threadpool(
        bot.reply,
        request.query,
        conversation,
        persona,
    )
    conversations.append(session_id, "user", request.query)
    conversations.append(session_id, "assistant", answer)
    return AgentAnswer(response=answer)
