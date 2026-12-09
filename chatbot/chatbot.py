"""DSPy chatbot core for Nous Research DeepSeek."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import dspy


NOUS_BASE_URL = os.getenv(
    "NOUS_BASE_URL",
    "https://inference-api.nousresearch.com/v1",
).rstrip("/")
NOUS_MODEL = os.getenv("NOUS_MODEL", "deepseek/deepseek-v4-pro-0813")
MOCK_MODE = os.getenv("CHATBOT_MOCK", "1").strip().lower() in {
    "1",
    "true",
    "yes",
}

PERSONAS = {
    "Helpful Assistant": (
        "Be practical, accurate, approachable, and moderately concise."
    ),
    "Concise Expert": (
        "Answer with technical precision. Lead with the result and omit filler."
    ),
    "Socratic Tutor": (
        "Teach step by step. Use a short guiding question when it helps learning."
    ),
    "French Guide": (
        "Respond naturally in French unless the user explicitly requests another "
        "language. Be warm, clear, and concise."
    ),
    "British Advisor": (
        "Respond in polished British English with measured phrasing and light dry "
        "wit, while remaining helpful and precise."
    ),
    "Mandarin Chinese Guide": (
        "Respond naturally in Simplified Chinese unless the user explicitly requests "
        "another language. Be friendly, clear, and concise."
    ),
}

PERSONA_VOICES = {
    "French Guide": "Thomas",
    "British Advisor": "Daniel",
    "Mandarin Chinese Guide": "Tingting",
}


class ChatSignature(dspy.Signature):
    """Respond helpfully and concisely to the latest user message.

    Use the conversation only as context. Say when you are uncertain. Do not
    claim to have performed an action unless the conversation proves it.
    """

    persona: str = dspy.InputField(desc="Required response persona and style.")
    conversation: str = dspy.InputField(desc="Recent conversation turns.")
    message: str = dspy.InputField(desc="The user's latest message.")
    answer: str = dspy.OutputField(desc="A concise answer suitable for text and speech.")


class DspyChatbot:
    """DSPy program with an injectable program for zero-network tests."""

    def __init__(self, program: Any | None = None, mock: bool | None = None):
        self.mock = MOCK_MODE if mock is None else mock
        if program is not None:
            self.program = program
            return
        if self.mock:
            self.program = None
            return

        api_key = os.getenv("NOUS_API_KEY") or os.getenv("NOUS_KEY")
        if not api_key:
            raise RuntimeError(
                "NOUS_API_KEY is missing. Export it in ~/.zshrc or use CHATBOT_MOCK=1."
            )

        lm = dspy.LM(
            f"openai/{NOUS_MODEL}",
            api_base=NOUS_BASE_URL,
            api_key=api_key,
            cache=os.getenv("DSPY_CACHE", "1") != "0",
            temperature=0.2,
            max_tokens=800,
        )
        dspy.configure(lm=lm)
        self.program = dspy.Predict(ChatSignature)

    def reply(
        self,
        message: str,
        conversation: str,
        persona: str = "Helpful Assistant",
    ) -> str:
        persona_instruction = PERSONAS.get(persona, PERSONAS["Helpful Assistant"])
        if self.mock:
            return f"Mock {persona} reply: I heard “{message.strip()}”."
        prediction = self.program(
            persona=f"{persona}: {persona_instruction}",
            conversation=conversation or "No earlier conversation.",
            message=message,
        )
        answer = str(getattr(prediction, "answer", "")).strip()
        return answer or "I could not produce a response."


def render_conversation(messages: list[dict[str, str]], max_turns: int = 12) -> str:
    recent = messages[-(max_turns * 2) :]
    if not recent:
        return "No earlier conversation."
    return "\n".join(
        f"{item['role'].title()}: {item['content']}" for item in recent
    )


def local_speech(text: str, voice: str | None = None) -> bytes | None:
    """Render browser-compatible WAV speech locally with macOS ``say``."""
    if (
        platform.system() != "Darwin"
        or shutil.which("say") is None
        or shutil.which("afconvert") is None
    ):
        return None

    with tempfile.TemporaryDirectory() as temp_directory:
        aiff_path = Path(temp_directory) / "speech.aiff"
        wav_path = Path(temp_directory) / "speech.wav"
        say_command = ["say"]
        if voice:
            say_command.extend(["-v", voice])
        say_command.extend(["-o", str(aiff_path), text])
        subprocess.run(
            say_command,
            check=True,
            capture_output=True,
            timeout=60,
        )
        subprocess.run(
            [
                "afconvert",
                str(aiff_path),
                str(wav_path),
                "-f",
                "WAVE",
                "-d",
                "LEI16",
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
        return wav_path.read_bytes()
