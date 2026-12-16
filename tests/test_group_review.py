"""table-review/group_review.py: many groups in one process, each with its own harness_text and qc."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "table-review"))

from fastapi import FastAPI, HTTPException  # noqa: E402
import group_review  # noqa: E402

HARNESS = """from pathlib import Path
BASE = Path(__file__).resolve().parent.parent
def files():
    return (BASE / "files.txt").read_text().split()
"""
QC = """import json
import harness_text as ht
BASE_CACHE = ht.BASE / "out" / "qc-base.json"
def load_approval(stem):
    p = ht.BASE / "approvals" / (stem + ".json")
    return json.loads(p.read_text()) if p.exists() else {"pages": {}}
def save_approval(stem, pages, doc, harness):
    p = ht.BASE / "approvals" / (stem + ".json")
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps({"pages": pages}))
    return {"pages": pages}
def refresh():
    return {"summary": {"group": ht.BASE.name}}
"""


class GroupReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name, stem in (("group-01-a", "alpha"), ("group-02-b", "beta")):
            d = self.root / name
            for sub in ("src", "out"):
                (d / sub).mkdir(parents=True)
            (d / "src" / "harness_text.py").write_text(HARNESS)
            (d / "src" / "qc.py").write_text(QC)
            (d / "src" / "review.html").write_text(f"<body>{stem}<script>fetch('/api/approvals')</script></body>")
            (d / "files.txt").write_text(f"pdfs/{stem}.pdf\n")
            (d / "out" / "qc-base.json").write_text(json.dumps({"harness": {}, "documents": [{"document_id": stem}]}))
        (self.root / "secret.txt").write_text("outside")
        self.reviews = group_review.GroupReviews(self.root)

    def get(self, name, rest):
        return self.reviews.handle(name, rest, "GET")

    def post(self, name, rest, body):
        return self.reviews.handle(name, rest, "POST", json.dumps(body).encode())

    def test_page_is_rewritten_to_its_own_group(self):
        for name, stem in (("group-01-a", "alpha"), ("group-02-b", "beta")):
            page = self.get(name, "src/review.html").body.decode()
            self.assertIn(stem, page)
            self.assertIn(f"fetch('/g/{name}/api/approvals')", page)
            self.assertIn(f'src="/g/{name}/api/spec-diagnostics.js"', page)

    def test_approvals_are_saved_in_the_right_group(self):
        self.assertEqual(json.loads(self.post("group-01-a", "api/approvals/alpha", {"pages": {"1": "x"}}).body)["pages"], 1)
        self.post("group-02-b", "api/approvals/beta", {"pages": {"2": "y"}})
        self.assertEqual(json.loads(self.get("group-01-a", "api/approvals").body), {"alpha": {"1": "x"}})
        self.assertEqual(json.loads(self.get("group-02-b", "api/approvals").body), {"beta": {"2": "y"}})
        self.assertFalse((self.root / "group-01-a" / "approvals" / "beta.json").exists())

    def test_a_document_of_another_group_is_refused(self):
        self.assertEqual(self.post("group-01-a", "api/approvals/beta", {"pages": {}}).status_code, 404)
        self.assertEqual(self.post("group-01-a", "src/review.html", {}).status_code, 404)

    def test_files_stay_inside_the_group(self):
        for rest in ("../secret.txt", "%2e%2e/secret.txt", "src/../../secret.txt", str(self.root / "secret.txt"), "src"):
            with self.assertRaises(HTTPException) as caught:
                self.get("group-01-a", rest)
            self.assertEqual(caught.exception.status_code, 404, rest)

    def test_unknown_and_unbuilt_groups(self):
        with self.assertRaises(HTTPException) as caught:
            self.get("group-09-none", "src/review.html")
        self.assertEqual(caught.exception.status_code, 404)
        (self.root / "group-01-a" / "out" / "qc-base.json").unlink()
        with self.assertRaises(HTTPException) as caught:
            self.get("group-01-a", "src/review.html")
        self.assertEqual(caught.exception.status_code, 503)

    def test_route_is_registered(self):
        app = FastAPI()
        group_review.register(app, self.root)
        self.assertIn("/g/{name}/{rest:path}", [r.path for r in app.routes])


if __name__ == "__main__":
    unittest.main()
