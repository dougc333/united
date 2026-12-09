"""Tests that never call Nous or a speech service."""

from types import SimpleNamespace
from unittest import TestCase

from chatbot import PERSONAS, PERSONA_VOICES, DspyChatbot, render_conversation


class FakeProgram:
    def __call__(self, **kwargs):
        return SimpleNamespace(answer=f"Answer to: {kwargs['message']}")


class ChatbotTests(TestCase):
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
