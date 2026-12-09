"""Correction loop: scoring, acceptance guard, sanitiser, and the FastAPI endpoint with a fake LLM.
    bin/py -m unittest tests.test_correct_loop -v"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "correct"))
import loop  # noqa: E402

TEXT = "Plan name Gold. Monthly premium 120 dollars. Deductible 500 dollars. Copay 20 dollars per visit."
GOOD = "<h1>Plan name Gold</h1><table><tr><td>Monthly premium</td><td>120 dollars</td></tr><tr><td>Deductible</td><td>500 dollars</td></tr><tr><td>Copay</td><td>20 dollars per visit</td></tr></table>"
BAD = "<p>Plan name Gold Monthly premium</p>"
INVENTED = GOOD + "<p>Guaranteed lowest price anywhere nationwide today</p>"


def fake(*answers):
    it = iter(answers)
    return lambda png, draft, fmt, fb: next(it)


class LoopTests(unittest.TestCase):
    def test_sanitize_drops_scripts_and_attrs(self):
        out = loop.sanitize('<p onclick="x()">hi<script>alert(1)</script></p><td colspan="2" style="x">a</td><img src=x>')
        self.assertEqual(out, "<p>hi</p><td colspan=\"2\">a</td>")

    def test_unscored_when_text_layer_is_tiny(self):
        self.assertFalse(loop.score("<p>hello</p>", loop.words("hello"))["scored"])

    def test_accepts_improvement_and_stops_at_target(self):
        r = loop.correct_page(b"", TEXT, BAD, "html", fake({"html": GOOD, "changes": ["added rows"], "done": False}), max_iters=3, target=0.95)
        self.assertEqual(r["html"], GOOD)
        self.assertTrue(r["improved"] and r["verified"])
        self.assertEqual(r["iterations"][-1]["stopped"], "target reached")

    def test_rejects_invented_text(self):
        draft = GOOD.replace("per visit", "per")        # slightly wrong, so the loop calls the model
        r = loop.correct_page(b"", TEXT, draft, "html", fake({"html": INVENTED, "changes": ["added tagline"], "done": False}), target=1.0)
        self.assertEqual(r["html"], draft)
        self.assertFalse(r["improved"])
        self.assertIn("kept the previous", r["iterations"][0]["stopped"])

    def test_llm_error_keeps_draft(self):
        def boom(*a):
            raise RuntimeError("down")
        r = loop.correct_page(b"", TEXT, BAD, "html", boom)
        self.assertEqual(r["html"], BAD)
        self.assertIn("llm error", r["iterations"][0]["stopped"])

    def test_unscored_page_runs_until_done(self):
        r = loop.correct_page(b"", "", "scan text", "markdown", fake({"html": "<p>scan text</p>", "changes": ["tagged"], "done": True}))
        self.assertFalse(r["verified"])
        self.assertEqual(r["html"], "<p>scan text</p>")


class ServerTests(unittest.TestCase):
    def test_endpoint(self):
        import pymupdf
        from fastapi.testclient import TestClient
        import server
        pdfs = sorted((ROOT / "pdfs").rglob("*.pdf"))
        self.assertTrue(pdfs, "no PDFs under pdfs/")
        rel = str(pdfs[0].relative_to(ROOT))
        server.app.dependency_overrides[server.get_llm] = lambda: fake({"html": "<p>x</p>", "changes": ["c"], "done": True})
        try:
            c = TestClient(server.app)
            self.assertTrue(c.get("/api/health").json()["ok"])
            self.assertEqual(c.post("/api/correct", json={"pdf": "../etc/passwd", "page": 1}).status_code, 404)
            self.assertEqual(c.post("/api/correct", json={"pdf": rel, "page": 99999}).status_code, 404)
            r = c.post("/api/correct", json={"pdf": rel, "page": 1, "max_iters": 1})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn("iterations", r.json())
        finally:
            server.app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
