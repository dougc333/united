"""Deterministic $0 unit tests for `united/pipelines/` via `united/adapters.py` (`ScriptedLM`, zero network calls)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest

from united import adapters
from united.llm import BudgetExceeded, LM, OutputTruncated, ScriptedLM, _cache_key, spending_report
from united.types import ChunkRecord, DoclingTable, PageData, WordBox


def _make_word_lines(lines_with_xy: list[tuple[float, float, str]]) -> list[WordBox]:
    """Helper to convert `(x0, y0, line_text)` tuples into realistic `WordBox` dicts."""
    boxes: list[WordBox] = []
    for x0, y0, text in lines_with_xy:
        cur_x = x0
        for token in text.split():
            w = max(len(token) * 3.1, 6.0)
            boxes.append({"x0": round(cur_x, 2), "y0": y0, "x1": round(cur_x + w, 2), "y1": y0 + 10.0, "text": token})
            cur_x += w + 2.5
    return boxes


class TestRoutePagePipeline(unittest.TestCase):
    def test_routes_all_five_categories_and_ignores_blank_forms_and_vector_bombs(self) -> None:
        # 1. Provider directory -> SQL table route
        r_dir = adapters.run_route_page(
            {
                "rel_path": "pdfs/www.uhc.com/communityplan/assets/plandocuments/providerdirectory/ID-IMPlus-Provider-Directory-EN.pdf",
                "page_num": 25,
                "kind": "text",
                "word_count": 520,
                "n_rect": 12,
                "aligned_table_rows": 18,
            }
        )
        self.assertEqual(r_dir["category"], "provider_directory")

        # 2. Blank fillable form -> ignore (even inside a mixed brochure PDF)
        r_form = adapters.run_route_page(
            {
                "rel_path": "pdfs/www.uhc.com/CA-SignatureValue-brochure-and-enrollment-form.pdf",
                "page_num": 6,
                "kind": "text",
                "word_count": 140,
                "widget_count": 14,
                "form_cue": 1,
            }
        )
        self.assertEqual(r_form["category"], "ignore")
        self.assertTrue(r_form["is_blank_form"])

        # 3. Decorative vector bomb -> ignore
        r_bomb = adapters.run_route_page(
            {
                "rel_path": "pdfs/www.uhc.com/cover.pdf",
                "page_num": 1,
                "kind": "text",
                "word_count": 8,
                "num_count": 0,
                "cdrawings": 4200,
                "is_vector_bomb": 1,
            }
        )
        self.assertEqual(r_bomb["category"], "ignore")

        # 4. Raster scan -> raster_scans
        r_scan = adapters.run_route_page(
            {
                "rel_path": "pdfs/www.uhc.com/scanned-amendment.pdf",
                "page_num": 2,
                "kind": "image_only",
                "word_count": 3,
                "img_count": 1,
                "img_ratio": 0.92,
            }
        )
        self.assertEqual(r_scan["category"], "raster_scans")

        # 5. KFF / EY quantitative figure (even when chart bars add n_rect!) -> kff_ey_figures
        r_fig = adapters.run_route_page(
            {
                "rel_path": "pdfs/files.kff.org/Employer-Health-Benefits-Survey-2025.pdf",
                "page_num": 44,
                "kind": "text",
                "word_count": 180,
                "num_count": 22,
                "n_rect": 18,
                "n_curve": 64,
                "n_fills": 8,
                "draw_frac": 0.31,
                "caption_cue": 1,
            }
        )
        self.assertEqual(r_fig["category"], "kff_ey_figures")
        self.assertTrue(r_fig["has_kff_ey_figure"])

        # 6. Clean prose -> prose
        r_prose = adapters.run_route_page(
            {
                "rel_path": "pdfs/www.uhc.com/member-handbook.pdf",
                "page_num": 12,
                "kind": "text",
                "word_count": 340,
                "num_count": 4,
                "aligned_table_rows": 0,
                "n_hlines": 0,
                "n_rect": 0,
                "n_curve": 0,
                "n_fills": 0,
                "col_peaks": 2,
            }
        )
        self.assertEqual(r_prose["category"], "prose")

        # 7. Ruled / whitespace-aligned table -> native_tables
        r_tbl = adapters.run_route_page(
            {
                "rel_path": "pdfs/www.uhc.com/pdl-formulary.pdf",
                "page_num": 19,
                "kind": "text",
                "word_count": 290,
                "num_count": 38,
                "aligned_table_rows": 24,
                "n_hlines": 18,
                "n_rect": 6,
            }
        )
        self.assertEqual(r_tbl["category"], "native_tables")


class TestProvidersAndProsePipelines(unittest.TestCase):
    def test_extract_providers_respects_multicolumn_gutters(self) -> None:
        # 2-column synthetic directory page (left x=42, right x=330 on 612pt width)
        words = _make_word_lines(
            [
                (42.0, 90.0, "Smith, Alice, MD"),
                (42.0, 104.0, "Internal Medicine"),
                (42.0, 118.0, "NPI: 1234567890"),
                (42.0, 132.0, "100 Main St"),
                (42.0, 146.0, "Seattle, WA 98101"),
                (42.0, 160.0, "(206) 555-0100"),
                (42.0, 174.0, "Languages Spoken: Spanish, French"),
                (42.0, 188.0, "Accepting New Patients"),
                (330.0, 90.0, "Jones, Robert, DO"),
                (330.0, 104.0, "Cardiology"),
                (330.0, 118.0, "NPI: 9876543210"),
                (330.0, 132.0, "250 Pine Ave"),
                (330.0, 146.0, "Bellevue, WA 98004"),
                (330.0, 160.0, "(425) 555-0199"),
                (330.0, 174.0, "Accepting Existing Patients Only"),
            ]
        )
        page: PageData = {"rel_path": "pdfs/dir.pdf", "page_num": 10, "width": 612.0, "height": 792.0, "words": words}
        rows = adapters.run_extract_providers(page)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["provider_name"], "Smith, Alice, MD")
        self.assertEqual(rows[0]["npi"], "1234567890")
        self.assertEqual(rows[0]["specialty"], "Internal Medicine")
        self.assertEqual(rows[0]["city"], "Seattle")
        self.assertEqual(rows[0]["state"], "WA")
        self.assertEqual(rows[0]["zip_code"], "98101")
        self.assertEqual(rows[0]["languages"], "Spanish, French")
        self.assertIs(rows[0]["accepting_new"], True)

        self.assertEqual(rows[1]["provider_name"], "Jones, Robert, DO")
        self.assertEqual(rows[1]["npi"], "9876543210")
        self.assertEqual(rows[1]["city"], "Bellevue")
        self.assertIs(rows[1]["accepting_new"], False)

    def test_extract_prose_preserves_two_column_order_and_reflow_safe_hash(self) -> None:
        left_lines = [(40.0, 100.0 + i * 14.0, f"Left column sentence number {i} about prior authorization rules.") for i in range(5)]
        right_lines = [(330.0, 100.0 + i * 14.0, f"Right column sentence number {i} about appeal timelines.") for i in range(5)]
        page_a: PageData = {"doc_id": "docA", "page_num": 3, "width": 612.0, "height": 792.0, "words": _make_word_lines(left_lines + right_lines)}
        chunks_a = adapters.run_extract_prose(page_a)
        self.assertEqual(len(chunks_a), 1)
        txt = chunks_a[0]["text"]
        self.assertLess(txt.index("Left column sentence number 4"), txt.index("Right column sentence number 0"))
        self.assertTrue(chunks_a[0]["chunk_hash"].startswith("p:"))

        # Reflowed single-column version with identical token sequence produces the exact same chunk_hash!
        reflow_lines = [(50.0, 90.0 + i * 13.0, ln[2]) for i, ln in enumerate(left_lines + right_lines)]
        page_b: PageData = {"doc_id": "docB", "page_num": 4, "width": 612.0, "height": 792.0, "words": _make_word_lines(reflow_lines)}
        chunks_b = adapters.run_extract_prose(page_b)
        self.assertEqual(chunks_a[0]["chunk_hash"], chunks_b[0]["chunk_hash"])


class TestTablesPipeline(unittest.TestCase):
    def test_clean_docling_table_strips_wrapper_attaches_footnote_and_calls_zero_lms(self) -> None:
        words = _make_word_lines(
            [
                (50.0, 210.0, "Tier 1 $10.00"),
                (50.0, 235.0, "Tier 2 $35.00"),
                (50.0, 320.0, "Note: Prior authorization applies to specialty tiers."),
            ]
        )
        page: PageData = {"doc_id": "pdl.pdf", "page_num": 5, "width": 612.0, "height": 792.0, "words": words}

        def fake_docling(_: PageData) -> list[DoclingTable]:
            return [
                {
                    "table_id": "p0005-t0",
                    "bbox": [45.0, 200.0, 520.0, 300.0],
                    "heading": "Outpatient Prescription Copays",
                    "html": '<div class="table-context"><h3>Wrapper</h3><table><tr><th>Tier</th><th>Copay</th></tr><tr><td>Tier 1</td><td>$10.00</td></tr><tr><td>Tier 2</td><td>$35.00</td></tr></table></div>',
                }
            ]

        lm = ScriptedLM([])  # Must never be called when QA passes!
        res = adapters.run_extract_tables(page, docling=fake_docling, lm=lm)
        self.assertTrue(res["qa_passed"])
        self.assertFalse(res["used_lm_fallback"])
        self.assertEqual(len(lm.calls), 0)
        self.assertNotIn("table-context", res["html"])
        self.assertIn("table-footnote", res["html"])
        self.assertIn("Note: Prior authorization applies", res["html"])

    def test_boxed_prose_fake_table_reclassified_to_prose_at_zero_cost(self) -> None:
        page: PageData = {"doc_id": "eoc.pdf", "page_num": 2, "width": 612.0, "height": 792.0, "words": []}
        long_notice = "IMPORTANT MEMBER NOTICE: " + ("Call customer care within 60 days of enrollment. " * 6)

        def fake_docling(_: PageData) -> list[DoclingTable]:
            return [{"table_id": "p0002-t0", "bbox": [40, 100, 560, 240], "html": f"<table><tr><td>{long_notice}</td></tr></table>"}]

        res = adapters.run_extract_tables(page, docling=fake_docling, lm=ScriptedLM([]))
        self.assertTrue(res["qa_passed"])
        self.assertEqual(len(res["tables"]), 1)
        self.assertEqual(res["tables"][0]["kind"], "prose")
        self.assertTrue(res["tables"][0]["chunk_hash"].startswith("p:"))

    def test_cross_row_bleed_fails_qa_and_escalates_to_scripted_lm_repair(self) -> None:
        words = _make_word_lines([(50.0, 210.0, "Drugs $12.00 maximum DME Full coverage")])
        page: PageData = {"doc_id": "badgercare.pdf", "page_num": 3, "width": 612.0, "height": 792.0, "words": words, "png_bytes": b"FAKEPNG"}

        def bled_docling(_: PageData) -> list[DoclingTable]:
            return [
                {
                    "table_id": "p0003-t0",
                    "bbox": [40.0, 200.0, 560.0, 300.0],
                    "html": (
                        "<table><tr><th>Service</th><th>Coverage</th></tr>"
                        "<tr><td>Drugs</td><td>Co-payments limited to $12.00 per month. OTC excluded from this</td></tr>"
                        "<tr><td>Durable Medical Equipment</td><td>$12.00 maximum. Full coverage.</td></tr></table>"
                    ),
                }
            ]

        repaired_html = (
            "<table><tr><th>Service</th><th>Coverage</th></tr>"
            "<tr><td>Drugs</td><td>Co-payments limited to $12.00 per month. OTC excluded from this $12.00 maximum.</td></tr>"
            "<tr><td>Durable Medical Equipment</td><td>Full coverage.</td></tr></table>"
        )
        lm = ScriptedLM([repaired_html])
        res = adapters.run_extract_tables(page, docling=bled_docling, lm=lm)
        self.assertIn("cross_row_bleed:row_2", res["qa_issues"])
        self.assertTrue(res["used_lm_fallback"])
        self.assertTrue(res["qa_passed"])
        self.assertEqual(len(lm.calls), 1)
        self.assertIn("OTC excluded from this $12.00 maximum.", res["html"])


class TestScansFiguresAndBM25Pipelines(unittest.TestCase):
    def test_extract_scan_strips_fences_and_recovers_output_truncated(self) -> None:
        lm = ScriptedLM(["```html\n<h2>Scanned Addendum</h2><p>Effective 01/01/2026</p>\n```"])
        out = adapters.run_extract_scan(b"PNGDATA", lm=lm)
        self.assertEqual(out, "<h2>Scanned Addendum</h2><p>Effective 01/01/2026</p>")

        lm_trunc = ScriptedLM([OutputTruncated("<p>Partial scan 99.5%</p>", model="fake-vlm", max_tokens=512)])
        self.assertEqual(adapters.run_extract_scan(b"PNGDATA", lm=lm_trunc), "<p>Partial scan 99.5%</p>")

    def test_extract_figure_error_loop_feeds_back_missing_tokens_until_verified(self) -> None:
        # Attempt 1 omits "42%" -> loop sends missing-token feedback -> Attempt 2 includes all tokens & passes render check
        lm = ScriptedLM(
            [
                "<table><tr><th>Plan</th><th>Share</th></tr><tr><td>PPO</td><td>58%</td></tr></table>",
                "<table><tr><th>Plan</th><th>Share</th></tr><tr><td>PPO</td><td>58%</td></tr><tr><td>HDHP</td><td>42%</td></tr></table>",
            ]
        )
        res = adapters.run_extract_figure(
            crop_png=b"CHART_PNG",
            expected_tokens=["PPO", "58%", "HDHP", "42%"],
            render_png=lambda html_str: b"X" * 128,
            lm=lm,
        )
        self.assertTrue(res["passed"])
        self.assertEqual(res["attempts"], 2)
        self.assertEqual(res["missing_tokens"], [])
        self.assertEqual(len(lm.calls), 2)
        # Confirm Attempt 2 user prompt included verification feedback naming '42%'
        attempt2_prompt = lm.calls[1][1]["content"][0]["text"]
        self.assertIn("42%", attempt2_prompt)

    def test_chunk_dedup_merges_provenance_and_prevents_bm25_clone_pollution(self) -> None:
        boilerplate: ChunkRecord = {
            "chunk_hash": "p:111111111111111111111111",
            "kind": "prose",
            "text": "nondiscrimination notice language assistance services free of charge",
            "html": "<p>nondiscrimination notice</p>",
            "doc_ids": ["doc_1"],
            "page_num": 2,
        }
        clones = [{**boilerplate, "doc_ids": [f"doc_{i}"]} for i in range(1, 21)]
        target: ChunkRecord = {
            "chunk_hash": "t:222222222222222222222222",
            "kind": "table",
            "text": "bariatric surgery prior authorization language inpatient copay $250",
            "html": "<table><tr><td>bariatric surgery</td><td>$250</td></tr></table>",
            "doc_ids": ["clinical_policy_7"],
            "page_num": 9,
        }

        deduped = adapters.run_deduplicate_chunks(clones + [target])
        self.assertEqual(len(deduped), 2)
        self.assertEqual(len(deduped[0]["doc_ids"]), 20)

        idx = adapters.run_bm25_build([c["text"] for c in deduped])
        hits = adapters.run_bm25_search(idx, "bariatric surgery prior authorization", k=2)
        self.assertEqual(hits[0][0], 1)


class TestLMCacheAndBudgetBreaker(unittest.TestCase):
    def test_cached_reply_serves_at_zero_cost_and_uncached_respects_budget_cap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_cache = os.environ.get("UNITED_CACHE_DIR")
            old_budget = os.environ.get("UNITED_BUDGET_USD")
            try:
                os.environ["UNITED_CACHE_DIR"] = tmp
                os.environ["UNITED_BUDGET_USD"] = "0.05"

                lm = LM("deepseek/deepseek-chat", tag="unit-test")
                msgs = [{"role": "user", "content": "hello cached world"}]
                key = _cache_key(lm.model, lm.temperature, lm.max_tokens, msgs)
                cfile = Path(tmp) / "replies" / key[:2] / f"{key}.json"
                cfile.parent.mkdir(parents=True, exist_ok=True)
                cfile.write_text(json.dumps({"text": "CACHED_OK", "model": lm.model}), encoding="utf-8")

                # Cached call succeeds at $0 without touching network even if budget is later exceeded
                self.assertEqual(lm(msgs), "CACHED_OK")
                self.assertEqual(lm.usage()["cached_calls"], 1)

                # Simulate ledger reaching $0.05 -> next uncached call raises BudgetExceeded before network
                (Path(tmp) / "ledger.jsonl").write_text(
                    json.dumps(
                        {
                            "model": "deepseek/deepseek-chat",
                            "tag": "show/tables",
                            "input_tokens": 1200,
                            "output_tokens": 450,
                            "cost_usd": 0.05,
                            "seconds": 1.4,
                            "finish_reason": "stop",
                        }
                    )
                    + "\n",
                    encoding="utf-8",
                )
                with self.assertRaises(BudgetExceeded):
                    lm([{"role": "user", "content": "uncached call must stop"}])

                report = spending_report()
                self.assertIn("By model", report)
                self.assertIn("By tag and model", report)
                self.assertIn("show/tables", report)
            finally:
                if old_cache is None:
                    os.environ.pop("UNITED_CACHE_DIR", None)
                else:
                    os.environ["UNITED_CACHE_DIR"] = old_cache
                if old_budget is None:
                    os.environ.pop("UNITED_BUDGET_USD", None)
                else:
                    os.environ["UNITED_BUDGET_USD"] = old_budget

    def test_unknown_model_price_fails_before_paid_call_and_scripted_lm_supports_callables(self) -> None:
        with self.assertRaises(KeyError):
            LM("unknown-provider/nonexistent-model-xyz")

        fn_lm = ScriptedLM([lambda msgs: f"echo:{msgs[-1]['content']}", "steady"], repeat_last=True)
        self.assertEqual(fn_lm([{"role": "user", "content": "hi"}]), "echo:hi")
        self.assertEqual(fn_lm([{"role": "user", "content": "1"}]), "steady")
        self.assertEqual(fn_lm([{"role": "user", "content": "2"}]), "steady")


if __name__ == "__main__":
    unittest.main()
