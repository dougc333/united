from unittest import TestCase

from fastapi.testclient import TestClient

import api
from voicebridge import VoiceToken
from widget import render_widget


class FakeChatbot:
    def reply(self, message, conversation, persona):
        return f"DSPy answer to: {message}"


class VoiceBridgeTests(TestCase):
    def test_widget_contains_session_token_but_no_api_key(self):
        token = VoiceToken("wss://example.test", "short-lived", "room", "chatty")
        html = render_widget(token)
        self.assertIn("short-lived", html)
        self.assertNotIn("VOCAL_BRIDGE_API_KEY", html)
        self.assertIn("onAIAgentQuery", html)
        self.assertIn("http://127.0.0.1:8781/vocalbridge/query", html)

    def test_fastapi_health_and_query_contract(self):
        api.app.dependency_overrides[api.get_chatbot] = lambda: FakeChatbot()
        api.conversations.clear()
        try:
            client = TestClient(api.app)
            self.assertEqual(client.get("/health").status_code, 200)
            response = client.post(
                "/vocalbridge/query",
                json={"query": "hello", "session_id": "test-session"},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"response": "DSPy answer to: hello"})
        finally:
            api.app.dependency_overrides.clear()
