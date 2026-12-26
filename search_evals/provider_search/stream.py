"""Runs one question and gives each step while it happens. For the front end."""
from __future__ import annotations

import queue
import threading
from collections.abc import Iterator
from dataclasses import asdict

from provider_search.agent.session import Session


def stream(session: Session, message: str) -> Iterator[dict]:
    """The entries of the transcript as they are made, then one {"type": "end", ...} with the result, or {"type": "failed"}.
    The session needs a connection opened with read_only(path, any_thread=True). One question at a time for each session."""
    events: queue.Queue = queue.Queue()

    def work() -> None:
        try:
            events.put({"type": "end", **asdict(session.send(message))})
        except Exception as e:
            events.put({"type": "failed", "content": f"{type(e).__name__}: {e}"})

    session.on_event = events.put
    threading.Thread(target=work, daemon=True).start()
    while True:
        event = events.get()
        yield event
        if event["type"] in ("end", "failed"):
            return
