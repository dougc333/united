"""Every correction-loop iteration is kept beside page-NNN.html (fake LLM; no network).
    bin/py -m unittest tests.test_table_page_corrections -v"""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "correct"))
import extract_tables as et  # noqa: E402
from tests.test_extract_tables import PLAIN, SRC, WRONG, seq, src_pdf  # noqa: E402

SPEC = importlib.util.spec_from_file_location("table_review_server_corr", ROOT / "table-review" / "server.py")
server = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = server
SPEC.loader.exec_module(server)


def run_loop(answers, max_loop=3):
    return et.extract(src_pdf(), "visual", max_loop, 0.99, None, PLAIN,
                      visual_model=seq(*answers), keep_html=True, draft_format="html")


class KeepHtml(unittest.TestCase):
    def test_every_iteration_carries_its_html_only_when_asked(self):
        better = {"html": SRC, "changes": ["styled"], "done": False}
        res = run_loop([{"html": WRONG, "changes": ["worse"], "done": False}, better])
        self.assertTrue(all("html" in it for it in res["iterations"] if "stopped" not in it or it.get("accepted") is not None))
        off = et.extract(src_pdf(), "visual", 2, 0.99, None, PLAIN, visual_model=seq(better, better))
        self.assertTrue(all("html" not in it for it in off["iterations"]))


class Saved(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig = Path(self.tmp.name) / "page-008.html"
        self.orig.write_text(PLAIN)

    def tearDown(self):
        self.tmp.cleanup()

    def test_two_accepted_iterations_keep_both_versions_and_the_original(self):
        v1 = SRC.replace("Copay", "Copay ")                 # distinct candidates that both improve the layout score
        res = {"model": "m", "target": 0.99, "score": {"f1": 1.0}, "similarity": 0.9, "improved": True, "html": SRC,
               "iterations": [{"iter": 1, "accepted": True, "similarity": 0.5, "html": v1}, {"iter": 2, "accepted": True, "similarity": 0.9, "html": SRC}]}
        rec = server._tp_save_correction(self.orig, 8, res, "visual", 3)
        d = Path(self.tmp.name)
        self.assertEqual(self.orig.read_text(), PLAIN)                     # the Docling original is untouched
        self.assertEqual((d / "page-008.r1.iter-1.html").read_text(), v1)
        self.assertEqual((d / "page-008.r1.iter-2.html").read_text(), SRC)
        self.assertEqual((d / "page-008.fixed.html").read_text(), SRC)
        self.assertEqual([i["file"] for i in rec["iterations"]], ["page-008.r1.iter-1.html", "page-008.r1.iter-2.html"])
        self.assertTrue(all("html" not in i for i in json.loads((d / "page-008.corrections.json").read_text())["runs"][0]["iterations"]))

    def test_a_second_run_never_overwrites_the_first(self):
        res = {"model": "m", "improved": False, "html": None, "iterations": [{"iter": 1, "accepted": False, "html": WRONG}]}
        server._tp_save_correction(self.orig, 8, res, "visual", 1)
        server._tp_save_correction(self.orig, 8, res | {"iterations": [{"iter": 1, "accepted": False, "html": WRONG + "2"}]}, "text", 1)
        d = Path(self.tmp.name)
        self.assertEqual((d / "page-008.r1.iter-1.html").read_text(), WRONG)
        self.assertEqual((d / "page-008.r2.iter-1.html").read_text(), WRONG + "2")
        self.assertFalse((d / "page-008.fixed.html").exists())            # nothing improved, so no fixed file

    def test_version_ids_are_validated(self):
        for bad in ("../x", "r1.iter-1/../../etc", "r.fixed", "iter-1"):
            with self.assertRaises(Exception):
                server._tp_html_file("pdfs/a/b.pdf", 8, bad)


if __name__ == "__main__":
    unittest.main()


class Paths(unittest.TestCase):
    def test_table_pages_live_in_colab_md_and_other_pages_under_doc_fixes(self):
        server._TP_KEYS["k"] = {"pdfs/a/b.pdf#8"}
        self.assertEqual(server._fix_orig("pdfs/a/b.pdf", 8), (server.TP_MD / "pdfs/a/b/page-008.html").resolve())
        self.assertEqual(server._fix_orig("pdfs/a/b.pdf", 3), (server.FIX_ROOT / "pdfs/a/b/page-003.html").resolve())
        with self.assertRaises(Exception):
            server._fix_orig("../../etc/passwd", 1)
        server._TP_KEYS.clear()


def _table(rows):
    return "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


ROWS = [["Trip Cancellation", "100 percent of insured trip cost, 50,000 maximum"], ["Hurricane and Weather", ""], ["Cancel for Work Reasons", "Included"],
        ["Trip Interruption", "175 percent of insured trip cost"], ["Baggage Loss", "250 per item, 1,000 maximum"]]
GOOD = [r[:] for r in ROWS]; GOOD[1][1] = "Included"


class Propagate(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [mock.patch.object(server, "TP_MD", root / "colab"), mock.patch.object(server, "FIX_ROOT", root / "fix"),
                        mock.patch.object(server, "_check_pdf_page", lambda *a: None)]
        for p in self.patches:
            p.start()
        server._TP_KEYS["k"] = {"pdfs/a/doc2.pdf#3", "pdfs/a/doc3.pdf#7"}
        self.src = ("pdfs/a/doc1.pdf", 4)                                    # a page outside the Colab set (lives under doc-fixes)
        self.write("fix/pdfs/a/doc1/page-004.html", "<p>one</p>" + _table(ROWS))
        self.write("colab/pdfs/a/doc2/page-003.html", "<h1>two</h1>" + _table(ROWS) + "<p>tail</p>")
        self.write("colab/pdfs/a/doc3/page-007.html", "<h1>three</h1>" + _table(ROWS))
        self.write("fix/pdfs/a/doc1/page-004.fixed.html", "<p>one</p>" + _table(GOOD).replace("<td>", "<td style='x'>"))
        server._PROP_CACHE.clear()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        server._TP_KEYS.clear()
        server._PROP_CACHE.clear()
        self.tmp.cleanup()

    def write(self, rel, text):
        f = Path(self.tmp.name) / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)

    def read(self, rel):
        return (Path(self.tmp.name) / rel).read_text()

    def test_a_collapsed_one_row_copy_is_found_but_other_amounts_are_not(self):
        collapsed = "<table><tr><td>" + " ".join(" ".join(r) for r in ROWS) + "</td></tr></table>"        # Docling put the whole table in one cell
        self.write("colab/pdfs/a/doc3/page-007.html", "<h1>three</h1>" + collapsed)
        other = [r[:] for r in ROWS]; other[0][1] = "100 percent of insured trip cost, 25,000 maximum"   # a different plan's amount
        self.write("colab/pdfs/a/doc2/page-003.html", "<h1>two</h1>" + _table(other))
        r = server.page_fix_propagate({"source": self.src[0], "page": 4, "apply": True})
        self.assertEqual((r["pages"], r["applied"]), (1, 1))
        self.assertIn("<td style='x'>Included</td>", self.read("colab/pdfs/a/doc3/page-007.fixed.html"))
        self.assertFalse((Path(self.tmp.name) / "colab/pdfs/a/doc2/page-003.fixed.html").exists())

    def test_dry_run_counts_without_writing(self):
        r = server.page_fix_propagate({"source": self.src[0], "page": 4, "apply": False})
        self.assertEqual((r["tables_changed"], r["pages"], r["documents"], r["applied"]), (1, 2, 2, 0))
        self.assertFalse((Path(self.tmp.name) / "colab/pdfs/a/doc2/page-003.fixed.html").exists())

    def test_apply_replaces_only_the_table_and_keeps_the_original(self):
        r = server.page_fix_propagate({"source": self.src[0], "page": 4, "apply": True})
        self.assertEqual(r["applied"], 2)
        fixed = self.read("colab/pdfs/a/doc2/page-003.fixed.html")
        self.assertIn("<h1>two</h1>", fixed); self.assertIn("<p>tail</p>", fixed)
        self.assertIn("<td style='x'>Included</td></tr><tr><td style='x'>Cancel", fixed)   # the corrected cell is there
        self.assertNotIn("<td></td>", fixed)
        self.assertNotIn("Included", self.read("colab/pdfs/a/doc2/page-003.html").split("Hurricane")[1].split("Cancel")[0])   # original untouched
        self.assertIn("propagated_from", json.loads(self.read("colab/pdfs/a/doc2/page-003.corrections.json")))

    def test_a_page_with_its_own_saved_fix_is_not_overwritten(self):
        self.write("colab/pdfs/a/doc3/page-007.fixed.html", "<p>hand fixed</p>")
        r = server.page_fix_propagate({"source": self.src[0], "page": 4, "apply": True})
        self.assertEqual((r["applied"], r["skipped_manual"]), (1, 1))
        self.assertEqual(self.read("colab/pdfs/a/doc3/page-007.fixed.html"), "<p>hand fixed</p>")

    def test_save_chosen_version_makes_it_the_fixed_file(self):
        self.write("fix/pdfs/a/doc1/page-004.r1.iter-1.html", "<p>candidate</p>")
        r = server.page_fix_save({"source": self.src[0], "page": 4, "version": "r1.iter-1"})
        self.assertEqual(self.read("fix/pdfs/a/doc1/page-004.fixed.html"), "<p>candidate</p>")
        self.assertTrue(json.loads(self.read("fix/pdfs/a/doc1/page-004.corrections.json"))["chosen"]["manual"])
        with self.assertRaises(Exception):
            server.page_fix_save({"source": self.src[0], "page": 4, "version": "orig"})
