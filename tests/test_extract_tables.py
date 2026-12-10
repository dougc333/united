"""PNG / single-page PDF table extraction with the corrective loop (fake LLMs; no network).
    bin/py -m unittest tests.test_extract_tables -v"""
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "correct"))
import extract_tables as et  # noqa: E402
import loop  # noqa: E402

CELL = "border:1px solid #000;padding:2px"
SRC = (f'<table style="border-collapse:collapse"><tr><th style="{CELL};background:#ddd">Benefit</th><th style="{CELL};background:#ddd">Copay</th></tr>'
       f'<tr><td style="{CELL}">Primary care visit</td><td style="{CELL}">20 dollars</td></tr>'
       f'<tr><td style="{CELL}">Specialist visit</td><td style="{CELL}">40 dollars</td></tr>'
       f'<tr><td style="{CELL}">Emergency room</td><td style="{CELL}">250 dollars</td></tr></table>')
PLAIN = ("<table><tr><td>Benefit</td><td>Copay</td></tr><tr><td>Primary care visit</td><td>20 dollars</td></tr>"
         "<tr><td>Specialist visit</td><td>40 dollars</td></tr><tr><td>Emergency room</td><td>250 dollars</td></tr></table>")
WRONG = "<p>Some unrelated words entirely different content here</p>"
REF = "Benefit Copay Primary care visit 20 dollars Specialist visit 40 dollars Emergency room 250 dollars"


def src_png() -> bytes:
    return et.render_html(SRC, (595, 842))


def src_pdf(pages: int = 1) -> bytes:
    import pymupdf
    d = pymupdf.open()
    for _ in range(pages):
        pg = d.new_page()
        pg.insert_text((72, 100), REF.replace(" Specialist", "\nSpecialist").replace(" Emergency", "\nEmergency"), fontsize=11)
    return d.tobytes()


def seq(*answers):
    it = iter(answers)
    return lambda *a: next(it)


class Tables(unittest.TestCase):
    def test_spans_are_expanded_into_a_grid(self):
        t = et.tables_from_html("<table><tr><th colspan=2>H</th></tr><tr><td rowspan=2>a</td><td>b</td></tr><tr><td>c</td></tr></table>")[0]
        self.assertEqual(t["grid"], [["H", "H"], ["a", "b"], ["a", "c"]])
        self.assertIn("| --- | --- |", t["markdown"])
        self.assertTrue(t["csv"].startswith("H,H"))

    def test_only_outer_tables_and_ignores_text_outside(self):
        self.assertEqual(len(et.tables_from_html("<p>x</p><table><tr><td><table><tr><td>in</td></tr></table></td></tr></table>")), 1)

    def test_markdown_tables(self):
        self.assertEqual(et.tables_from_markdown("intro\n| a | b |\n|---|---|\n| 1 | 2 |\n")[0]["grid"], [["a", "b"], ["1", "2"]])

    def test_visual_sanitizer_blocks_urls_and_scripts(self):
        out = et.sanitize_visual('<td style="border:1px solid #000;background:url(http://x/y);color:red" onclick="a()" colspan="2">a<script>x</script></td>')
        self.assertEqual(out, '<td style="border:1px solid #000;color:red" colspan="2">a</td>')


class Inputs(unittest.TestCase):
    def test_multi_page_pdf_needs_a_page(self):
        with self.assertRaises(et.BadInput):
            et.load_input(src_pdf(2))
        self.assertEqual(et.load_input(src_pdf(2), page=2)["page"], 2)

    def test_pdf_with_text_layer_uses_it_as_reference(self):
        i = et.load_input(src_pdf())
        self.assertEqual((i["kind"], i["reference"]), ("pdf", "text-layer"))
        self.assertIn("Emergency", i["ref_text"])

    def test_image_uses_ocr_reference(self):
        with mock.patch.object(et, "ocr_text", return_value=REF):
            i = et.load_input(src_png())
        self.assertEqual((i["kind"], i["reference"]), ("image", "ocr"))

    def test_rejects_garbage(self):
        with self.assertRaises(et.BadInput):
            et.load_input(b"not an image")


class Visual(unittest.TestCase):
    def test_similarity_orders_renderings(self):
        s = src_png()
        same = et.visual_similarity(s, et.render_html(SRC, (595, 842)))
        plain = et.visual_similarity(s, et.render_html(PLAIN, (595, 842)))
        wrong = et.visual_similarity(s, et.render_html(WRONG, (595, 842)))
        self.assertGreater(same, 0.99)
        self.assertGreater(same, plain)
        self.assertGreater(plain, wrong)

    def test_loop_improves_then_stops_on_target(self):
        r = et.visual_loop(src_png(), REF, "", seq({"html": PLAIN, "changes": ["built table"], "done": False},
                                                   {"html": SRC, "changes": ["added borders and header shading"], "done": False}), 4, 0.97)
        self.assertEqual([x.get("accepted") for x in r["iterations"][:2]], [True, True])
        self.assertTrue(r["improved"])
        self.assertGreater(r["similarity"], 0.97)
        self.assertEqual(r["iterations"][-1]["stopped"], "target reached")

    def test_loop_rejects_a_worse_candidate_and_keeps_the_best(self):
        r = et.visual_loop(src_png(), REF, SRC, seq({"html": WRONG, "changes": ["rewrote"], "done": False}), 3, 0.999)
        self.assertEqual(r["html"], et.sanitize_visual(SRC))
        self.assertFalse(r["improved"])
        self.assertEqual(len(r["iterations"]), 1)

    def test_max_loop_is_a_hard_limit(self):
        better = [PLAIN.replace("<td>Benefit", f"<td>Benefit{'!' * k}") for k in range(1, 8)]      # never reaches the target
        calls = []

        def llm(png, render, cur, fb):
            calls.append(1)
            return {"html": SRC.replace("Benefit", "Benefit", 1), "changes": ["x"], "done": False} if len(calls) == 1 else {"html": better[len(calls)], "changes": ["y"], "done": False}
        r = et.visual_loop(src_png(), "", "", llm, 2, 1.0)
        self.assertLessEqual(len(calls), 2)
        self.assertLessEqual(len(r["iterations"]), 2)


class Extract(unittest.TestCase):
    def test_text_mode_from_pdf_returns_tables(self):
        r = et.extract(src_pdf(), "text", 3, text_model=seq({"html": loop.sanitize(PLAIN), "changes": ["table"], "done": False}))
        self.assertEqual(r["reference"], "text-layer")
        self.assertEqual(r["table_count"], 1)
        self.assertEqual(r["tables"][0]["grid"][-1], ["Emergency room", "250 dollars"])
        self.assertTrue(r["improved"])

    def test_text_mode_from_png_uses_ocr_and_keeps_extraction_when_draft_is_empty(self):
        with mock.patch.object(et, "ocr_text", return_value=REF):
            r = et.extract(src_png(), "text", 2, text_model=seq({"html": loop.sanitize(PLAIN), "changes": ["transcribed"], "done": True}))
        self.assertEqual((r["input"], r["reference"]), ("image", "ocr"))
        self.assertEqual(r["tables"][0]["rows"], 4)

    def test_visual_mode_returns_render_and_similarity(self):
        with mock.patch.object(et, "ocr_text", return_value=REF):
            r = et.extract(src_png(), "visual", 3, visual_model=seq({"html": SRC, "changes": ["built"], "done": True}), include_render=True)
        self.assertGreater(r["similarity"], 0.99)
        self.assertTrue(r["render_png_b64"])
        self.assertEqual(r["tables"][0]["cols"], 2)

    def test_llm_failure_is_reported_not_raised(self):
        def boom(*a):
            raise RuntimeError("no key")
        with mock.patch.object(et, "ocr_text", return_value=REF):
            r = et.extract(src_png(), "visual", 2, visual_model=boom)
        self.assertIsNone(r["html"])
        self.assertIn("llm error", r["iterations"][0]["stopped"])


class Verify(unittest.TestCase):
    def test_good_html_passes_and_wrong_html_is_flagged(self):
        pdf = src_pdf()
        ok = et.verify(pdf, "<html><head><style>x{}</style></head><body>" + PLAIN + "</body></html>")
        self.assertEqual(ok["verdict"], "pass", ok["reasons"])
        bad = et.verify(pdf, "<body><p>Some unrelated words entirely different content here</p></body>")
        self.assertEqual(bad["verdict"], "review")
        self.assertTrue(any("recall" in r for r in bad["reasons"]))
        self.assertTrue(any("no table" in r for r in bad["reasons"]))

    def test_recall_threshold_is_adjustable(self):
        pdf = src_pdf()                                    # one word of 15 dropped = recall 0.933
        html = PLAIN.replace("<td>Benefit</td>", "")
        self.assertEqual(et.verify(pdf, html)["verdict"], "review")
        self.assertEqual(et.verify(pdf, html, min_recall=0.9)["verdict"], "pass")


class Endpoint(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        import server
        self.server, self.c = server, TestClient(server.app)
        self.ocr = mock.patch.object(et, "ocr_text", return_value=REF)
        self.ocr.start()

    def tearDown(self):
        self.server.app.dependency_overrides.clear()
        self.ocr.stop()

    def test_upload_png_text_and_visual_modes(self):
        self.server.app.dependency_overrides[self.server.get_llm] = lambda: seq({"html": loop.sanitize(PLAIN), "changes": ["a"], "done": True})
        self.server.app.dependency_overrides[self.server.get_visual_llm] = lambda: seq({"html": SRC, "changes": ["b"], "done": True})
        png = src_png()
        r = self.c.post("/api/extract", files={"file": ("t.png", png, "image/png")}, data={"mode": "text", "max_loop": "2"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["table_count"], 1)
        r = self.c.post("/api/extract", files={"file": ("t.png", png, "image/png")}, data={"mode": "visual", "max_loop": "2"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertGreater(r.json()["similarity"], 0.99)

    def test_validation(self):
        png = src_png()
        self.assertEqual(self.c.post("/api/extract", files={"file": ("t.png", png)}, data={"mode": "bogus"}).status_code, 422)
        self.assertEqual(self.c.post("/api/extract", files={"file": ("t.png", png)}, data={"max_loop": "99"}).status_code, 422)
        self.assertEqual(self.c.post("/api/extract", files={"file": ("x.txt", b"hello")}).status_code, 400)
        self.assertEqual(self.c.post("/api/extract", files={"file": ("m.pdf", src_pdf(3))}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
