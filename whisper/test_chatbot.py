"""Tests that never call Nous or a speech service."""

import io
import wave
from types import SimpleNamespace
from unittest import TestCase

import numpy as np

from chatbot import PERSONAS, PERSONA_VOICES, DspyChatbot, render_conversation
from transcriber import decode_pcm_wav


class FakeProgram:
    def __call__(self, **kwargs):
        return SimpleNamespace(answer=f"Answer to: {kwargs['message']}")


class ChatbotTests(TestCase):
    def test_browser_wav_decoding_without_pyav(self):
        samples = np.array([0, 16_384, -16_384, 0], dtype="<i2")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(16_000)
            wav_file.writeframes(samples.tobytes())

        decoded = decode_pcm_wav(buffer.getvalue())
        self.assertEqual(decoded.dtype, np.float32)
        np.testing.assert_allclose(decoded, [0.0, 0.5, -0.5, 0.0])

    def test_persona_choices_and_voices(self):
        self.assertEqual(len(PERSONAS), 6)
        self.assertEqual(PERSONA_VOICES["French Guide"], "Thomas")
        self.assertEqual(PERSONA_VOICES["British Advisor"], "Daniel")
        self.assertEqual(PERSONA_VOICES["Mandarin Chinese Guide"], "Tingting")

    def test_injected_program(self):
        program = FakeProgram()
        chatbot = DspyChatbot(program=program, mock=False)
        self.assertEqual(
            chatbot.reply("hello", "none", "Socratic Tutor"),
            "Answer to: hello",
        )

    def test_conversation_rendering(self):
        messages = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi"},
        ]
        self.assertEqual(
            render_conversation(messages),
            "User: Hello\nAssistant: Hi",
        )
