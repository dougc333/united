"""Server-side Vocal Bridge authentication helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import requests


VB_API_URL = "https://vocalbridgeai.com"


@dataclass(frozen=True)
class VoiceToken:
    connection_url: str
    token: str
    session_name: str
    agent_mode: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


def mint_token(
    api_key: str,
    agent_id: str = "",
    participant_name: str = "United VoiceBridge Demo",
) -> VoiceToken:
    """Mint a short-lived WebRTC token without exposing the API key."""
    if not api_key.strip():
        raise ValueError("VOCAL_BRIDGE_API_KEY is not configured.")

    headers = {
        "X-API-Key": api_key,
        "Content-Type": "application/json",
    }
    # Account-level keys require an agent ID. Agent-scoped keys do not.
    if agent_id.strip():
        headers["X-Agent-Id"] = agent_id.strip()

    response = requests.post(
        f"{VB_API_URL}/api/v1/token",
        headers=headers,
        json={"participant_name": participant_name},
        timeout=15,
    )
    if not response.ok:
        try:
            detail = response.json().get("detail") or response.json()
        except ValueError:
            detail = response.text[:500]
        raise RuntimeError(
            f"Vocal Bridge token request failed ({response.status_code}): {detail}"
        )
    data = response.json()
    return VoiceToken(
        connection_url=data.get("connection_url") or data["livekit_url"],
        token=data["token"],
        session_name=data["room_name"],
        agent_mode=data.get("agent_mode", ""),
    )
