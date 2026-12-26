"""Real-corpus integration tests ($0) exercising all 5 categories + `ignore` through `data.py` -> `adapters.py`.

Loads real PDFs, `rsi/data/corpus.db` features, and `table-extraction/docling/` outputs on disk.
Uses `ScriptedLM` for the gated VLM categories (`raster_scans`, `kff_ey_figures`, QA-failed table repair)
so the entire suite runs deterministically at $0.0000 API spend.
"""
from __future__ import annotations

import unittest

from united import adapters, data
from united.llm import ScriptedLM

_SKIP_NO_CORPUS = not data.CORPUS_DB.is_file()


@unittest.skipIf(_SKIP_NO_CORPUS, "Requires local rsi/data/corpus.db and corpus PDFs")
class TestCorpusFiveCategories(unittest.TestCase):
    def test_cat1_provider_directory_two_real_uhc_sources(self) -> None:
        id_pdf = "pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/ID-IMPlus-Provider-Directory-EN.pdf"
        wa_pdf = "pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/WA-AHE-Provider-Directory-King.pdf"

        self.assertEqual(adapters.run_route_page(data.load_page_features(id_pdf, 25))["category"], "provider_directory")
        self.assertEqual(adapters.run_route_page(data.load_page_features(wa_pdf, 60))["category"], "provider_directory")

        id_rows = adapters.run_extract_providers(data.load_page_data(id_pdf, 25))
        self.assertGreaterEqual(len(id_rows), 8)
        self.assertTrue(any(r["npi"] == "1639662802" and r["city"] == "Idaho Falls" for r in id_rows))

        wa_rows = adapters.run_extract_providers(data.load_page_data(wa_pdf, 60))
        self.assertGreaterEqual(len(wa_rows), 6)
        self.assertTrue(any(r["accepting_new"] is False and "Spanish" in r["languages"] or "Samoan" in r["languages"] for r in wa_rows))

    def test_cat2_prose_and_ignore_blank_forms_and_vector_bombs(self) -> None:
        prose_pdf = "pdfs/www.uhc.com/content/dam/uhcdotcom/en/Pharmacy/PDFs/pharmacy-pdl-connecticut-access-3t-sept-2026.pdf"
        r_prose = adapters.run_route_page(data.load_page_features(prose_pdf, 3))
        self.assertEqual(r_prose["category"], "prose")
        chunks = adapters.run_extract_prose(data.load_page_data(prose_pdf, 3))
        self.assertGreaterEqual(len(chunks), 1)
        self.assertTrue(chunks[0]["chunk_hash"].startswith("p:"))
        self.assertGreaterEqual(len(chunks[0]["text"].split()), 100)

        # Mixed brochure + enrollment form: p.5 is a benefit table, p.6 is a 99-widget blank form -> ignore
        mixed_pdf = "pdfs/www.uhc.com/content/dam/uhcdotcom/en/memberresources/forms/CA-SignatureValue-dental-V160-brochure-and-enrollment-form.pdf"
        self.assertEqual(adapters.run_route_page(data.load_page_features(mixed_pdf, 5))["category"], "native_tables")
        r_form = adapters.run_route_page(data.load_page_features(mixed_pdf, 6))
        self.assertEqual(r_form["category"], "ignore")
        self.assertTrue(r_form["is_blank_form"])

        # Decorative vector bomb (287,508 drawings, 9 words) -> ignore
        bomb_pdf = "pdfs/www.uhc.com/communityplan/assets/images/grandparents-day/Grandparents-Bookmark-Exercise-EN-ES.pdf"
        r_bomb = adapters.run_route_page(data.load_page_features(bomb_pdf, 1))
        self.assertEqual(r_bomb["category"], "ignore")

    def test_cat3_native_tables_real_docling_qa_and_fallback_path(self) -> None:
        badger_pdf = "pdfs/www.uhc.com/communityplan/assets/plandocuments/misc/badgercare-plus-covered-benefits-chart.pdf"
        self.assertEqual(adapters.run_route_page(data.load_page_features(badger_pdf, 3))["category"], "native_tables")

        # p.2 real Docling HTML triggers orphan_split_row; p.3 triggers cross_row_bleed (at $0)
        res_p2 = adapters.run_extract_tables(data.load_page_data(badger_pdf, 2), docling=data.load_precomputed_docling_tables)
        self.assertFalse(res_p2["qa_passed"])
        self.assertTrue(any("orphan_split_row" in x for x in res_p2["qa_issues"]))

        res_p3 = adapters.run_extract_tables(data.load_page_data(badger_pdf, 3), docling=data.load_precomputed_docling_tables)
        self.assertFalse(res_p3["qa_passed"])
        self.assertTrue(any("cross_row_bleed" in x for x in res_p3["qa_issues"]))

        # When an LM is injected on QA failure, tables.py escalates once and returns repaired HTML
        lm = ScriptedLM(["<table><tr><th>Service</th><th>Coverage</th></tr><tr><td>DME</td><td>Full coverage.</td></tr></table>"])
        repaired = adapters.run_extract_tables(
            data.load_page_data(badger_pdf, 3),
            docling=data.load_precomputed_docling_tables,
            lm=lm,
        )
        self.assertTrue(repaired["used_lm_fallback"])
        self.assertEqual(len(lm.calls), 1)

    def test_cat4_raster_scans_real_scanned_pdf_png_path(self) -> None:
        scan_pdf = "pdfs/www.uhc.com/communityplan/assets/plandocuments/memberinformation/MI-Medicaid-Hep-C-Disease-Management-EN.pdf"
        self.assertEqual(adapters.run_route_page(data.load_page_features(scan_pdf, 2))["category"], "raster_scans")

        page = data.load_page_data(scan_pdf, 2, render_dpi=120)
        png = page.get("png_bytes") or b""
        self.assertTrue(png.startswith(b"\x89PNG"))

        lm = ScriptedLM(["<h2>Hepatitis C Disease Management</h2><p>Call 1-800-555-0100.</p>"])
        out_html = adapters.run_extract_scan(png, lm=lm)
        self.assertIn("Hepatitis C", out_html)
        self.assertEqual(len(lm.calls), 1)

    def test_cat5_kff_ey_figures_real_kff_survey_chart_path(self) -> None:
        kff_pdf = "pdfs/files.kff.org/attachment/Employer-Health-Benefits-Survey-2025-Annual-Survey.pdf"
        r_fig = adapters.run_route_page(data.load_page_features(kff_pdf, 12))
        self.assertEqual(r_fig["category"], "kff_ey_figures")
        self.assertTrue(r_fig["has_kff_ey_figure"])

        crop_png, expected_tokens = data.crop_page_region(kff_pdf, 12, dpi=120)
        self.assertTrue(crop_png.startswith(b"\x89PNG"))
        self.assertGreater(len(expected_tokens), 0)

        # Attempt 1 omits all tokens -> feedback triggers Attempt 2 containing every real extracted token
        all_cells = "".join(f"<tr><td>{tok}</td></tr>" for tok in expected_tokens)
        lm = ScriptedLM(["<table><tr><td>incomplete</td></tr></table>", f"<table>{all_cells}</table>"])
        res = adapters.run_extract_figure(crop_png, expected_tokens=expected_tokens, render_png=lambda _: b"P" * 128, lm=lm)
        self.assertTrue(res["passed"])
        self.assertEqual(res["attempts"], 2)
        self.assertEqual(res["missing_tokens"], [])

    def test_post_stitch_chunk_dedup_and_bm25_on_real_docling_tables(self) -> None:
        raw = data.load_precomputed_table_chunks(limit_runs=150)
        self.assertGreater(len(raw), 50)
        deduped = adapters.run_deduplicate_chunks(raw)
        self.assertLessEqual(len(deduped), len(raw))
        idx = adapters.run_bm25_build([c["text"] for c in deduped])
        hits = adapters.run_bm25_search(idx, "prior authorization copay", k=5)
        self.assertGreater(len(hits), 0)


if __name__ == "__main__":
    unittest.main()
