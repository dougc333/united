"""Offline unit tests for src/dedup/box_judge.py and src/dedup/boxes.py.

    bin/py tests/test_box_judge.py    # also writes dedup/box-judge/tests.json for #/judge
"""
import io
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "dedup"))
import box_judge as bj  # noqa: E402
import boxes as bx  # noqa: E402

CASES = bj.build_cases("1")


class Boom:
    name = "boom"

    def judge(self, case, images):
        raise RuntimeError("provider down")


class Cases(unittest.TestCase):
    def test_case_set_is_balanced(self):
        kinds = {c["kind"] for c in CASES}
        self.assertEqual(kinds, {"good", "truncated", "oversized", "shifted", "missing_piece", "wrong_table", "footnote_missing"})
        good = sum(c["truth"]["correct"] for c in CASES)
        self.assertEqual(good, 6)
        self.assertGreater(len(CASES) - good, good)

    def test_truth_matches_independent_oracle(self):
        for c in CASES:
            self.assertEqual(bj.oracle(c), c["truth"]["correct"], c["id"])

    def test_boxes_stay_on_the_page(self):
        for c in CASES:
            for b in c["boxes"]:
                x0, y0, x1, y1 = b["bbox"]
                self.assertTrue(0 <= x0 < x1 <= b["page_w"] and 0 <= y0 < y1 <= b["page_h"], c["id"])

    def test_every_case_has_row_labels(self):
        for c in CASES:
            self.assertGreaterEqual(len(c["labels"]), 3, c["id"])

    def test_split_cases_have_one_box_per_page(self):
        for c in CASES:
            if c["kind"] == "good" and c["pieces"] > 1:
                self.assertEqual(len(c["boxes"]), c["pieces"])


class Footnote(unittest.TestCase):
    def test_good_boxes_include_the_footnote(self):
        for c in CASES:
            if c["kind"] == "good":
                self.assertTrue(c["footnote_labels"], c["id"])
                inside = bj.words_inside(bj.ROOT / c["pdf"], c["boxes"])
                for seq in c["footnote_labels"]:
                    self.assertTrue(bx.has_sequence(inside, seq), c["id"])

    def test_footnote_missing_cases_stop_above_the_footnote(self):
        cs = [c for c in CASES if c["kind"] == "footnote_missing"]
        self.assertGreaterEqual(len(cs), 3)
        for c in cs:
            inside = bj.words_inside(bj.ROOT / c["pdf"], c["boxes"])
            self.assertTrue(any(not bx.has_sequence(inside, seq) for seq in c["footnote_labels"]), c["id"])
            self.assertEqual(bj.rows_inside(bj.ROOT / c["pdf"], c["boxes"], c["labels"]), len(c["labels"]), c["id"])

    def test_footnote_box_extends_past_the_table_edge(self):
        for c in CASES:
            for b in c["real_boxes"]:
                if b.get("footnote"):
                    self.assertGreater(b["bbox"][3], b["table_bottom"] + 5, c["id"])

    def test_qr_code_callout_is_not_taken_as_footnote(self):
        for c in CASES:
            for b in c["real_boxes"]:
                self.assertNotIn("escanee", (b.get("footnote") or "").lower())

    def test_table_without_footnote_is_not_extended(self):
        import pymupdf

        c = next(c for c in CASES if c["kind"] == "wrong_table")
        b = c["boxes"][0]
        with pymupdf.open(bj.ROOT / c["pdf"]) as doc:
            fn = bx.footnote(doc[b["page"] - 1], b["bbox"], b["page_w"])
        self.assertTrue(fn is None or fn["y1"] - b["bbox"][3] < 120)


class Rendering(unittest.TestCase):
    def test_purple_box_is_drawn_on_the_page_image(self):
        import pymupdf

        c = next(x for x in CASES if x["kind"] == "good" and x["pieces"] == 1)
        pix = pymupdf.Pixmap(bj.render(c)[0])
        b = c["boxes"][0]
        k = pix.width / b["page_w"]
        x, y = int((b["bbox"][0] + b["bbox"][2]) / 2 * k), int(b["bbox"][1] * k)
        near = [pix.pixel(x, yy)[:3] for yy in range(max(y - 3, 0), y + 4)]
        self.assertTrue(any(abs(r - 125) < 30 and g < 70 and abs(bl - 207) < 30 for r, g, bl in near), near)

    def test_guide_tints_the_footnote_only_in_the_review_image(self):
        c = next(x for x in CASES if x["kind"] == "good" and x["pieces"] == 1)
        plain, guided = bj.render(c)[0], bj.render(c, guide=True)[0]
        self.assertNotEqual(plain, guided)
        self.assertEqual(plain, bj.render(c)[0])

    def test_one_image_per_box(self):
        for c in CASES:
            self.assertEqual(len(bj.render(c)), len(c["boxes"]), c["id"])

    def test_prompt_lists_rows_and_pages(self):
        c = CASES[0]
        p = bj.build_prompt(c)
        self.assertIn("purple", p)
        self.assertIn(f"page {c['boxes'][0]['page']}", p)
        self.assertEqual(p.count("\n- "), len(c["labels"]))


class Parsing(unittest.TestCase):
    def test_plain_fenced_and_wrapped_json(self):
        ok = '{"correct": false, "defect": "truncated", "reason": "rows missing"}'
        for text in (ok, f"```json\n{ok}\n```", f"Here is my answer: {ok} Thanks."):
            self.assertEqual(bj.parse_verdict(text)["defect"], "truncated")

    def test_rejects_bad_answers(self):
        for text in ("", "no json here", "{bad json}", '{"correct": "yes", "defect": "none"}',
                     '{"correct": true, "defect": "something else"}', '{"defect": "none"}', "[1, 2]"):
            self.assertIsNone(bj.parse_verdict(text), text)


class Scoring(unittest.TestCase):
    def test_known_toy_results(self):
        t = lambda ok, d="none": {"correct": ok, "defect": d}
        res = [
            {"truth": t(True), "verdict": {"correct": True, "defect": "none"}},
            {"truth": t(True), "verdict": {"correct": False, "defect": "shifted"}},
            {"truth": t(False, "truncated"), "verdict": {"correct": True, "defect": "none"}},
            {"truth": t(False, "truncated"), "verdict": {"correct": False, "defect": "truncated"}},
            {"truth": t(False, "shifted"), "verdict": None},
        ]
        s = bj.score(res)
        self.assertEqual((s["n"], s["parse_failures"]), (5, 1))
        self.assertEqual(s["accuracy"], 0.4)
        self.assertEqual(s["false_accept"], round(1 / 3, 3))
        self.assertEqual(s["false_reject"], 0.5)
        self.assertEqual(s["per_defect"]["truncated"], {"n": 2, "flagged": 1, "named_right": 1})


class Runner(unittest.TestCase):
    def test_perfect_mock_scores_100(self):
        s = bj.run(bj.Mock("perfect"), CASES)["summary"]
        self.assertEqual((s["accuracy"], s["false_accept"], s["false_reject"]), (1.0, 0.0, 0.0))

    def test_always_yes_mock_accepts_every_bad_box(self):
        s = bj.run(bj.Mock("yes"), CASES)["summary"]
        self.assertEqual((s["false_accept"], s["false_reject"]), (1.0, 0.0))

    def test_garbage_is_counted_not_crashed(self):
        self.assertEqual(bj.run(bj.Mock("garbage"), CASES)["summary"]["parse_failures"], len(CASES))

    def test_provider_exception_does_not_stop_the_run(self):
        r = bj.run(Boom(), CASES)
        self.assertEqual((r["summary"]["errors"], len(r["results"])), (len(CASES), len(CASES)))

    def test_max_calls_limits_the_number_of_calls(self):
        calls = []

        class Count(bj.Mock):
            def judge(self, case, images):
                calls.append(1)
                return super().judge(case, images)

        bj.run(Count("perfect"), CASES, max_calls=4)
        self.assertEqual(len(calls), 4)

    def test_noisy_mock_is_between_yes_and_perfect(self):
        a = bj.run(bj.Mock("noisy"), CASES)["summary"]["accuracy"]
        self.assertTrue(0.5 < a < 1.0, a)


class LiveSafety(unittest.TestCase):
    def test_live_provider_needs_a_key(self):
        old = os.environ.pop("NOUS_API_KEY", None)
        try:
            with self.assertRaises(SystemExit):
                bj.OpenAICompat("nous", "any-model")
        finally:
            if old:
                os.environ["NOUS_API_KEY"] = old

    def test_request_body_has_images_and_no_key(self):
        os.environ["NOUS_API_KEY"] = "sk-test-SECRET-123"
        p = bj.OpenAICompat("nous", "m")
        body = json.dumps(bj.payload(p.model, CASES[0], bj.render(CASES[0])))
        self.assertIn("data:image/png;base64,", body)
        self.assertNotIn("SECRET", body)

    def test_key_never_written_to_a_run_file(self):
        os.environ["NOUS_API_KEY"] = "sk-test-SECRET-123"
        p = bj.OpenAICompat("nous", "m")
        p.judge = lambda case, images: '{"correct": true, "defect": "none", "reason": "x"}'
        self.assertNotIn("SECRET", json.dumps(bj.run(p, CASES[:3])))

    def test_live_runs_only_with_the_live_flag(self):
        src = Path(bj.__file__).read_text()
        self.assertIn('"--live"', src)
        self.assertNotIn('default=["nous', src)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    res = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    fails = {str(t): m for t, m in res.failures + res.errors}

    def walk(s):
        for t in s:
            if isinstance(t, unittest.TestSuite):
                yield from walk(t)
            else:
                yield t

    out = [
        {"group": t.__class__.__name__, "name": t._testMethodName, "doc": (t._testMethodDoc or "").strip(),
         "status": "fail" if str(t) in fails else "pass", "detail": fails.get(str(t), "")[-600:]}
        for t in walk(suite)
    ]
    bj.OUT.mkdir(exist_ok=True)
    (bj.OUT / "tests.json").write_text(json.dumps(out, indent=1))
    print(f"{sum(o['status'] == 'pass' for o in out)}/{len(out)} passed")
    for o in out:
        if o["status"] == "fail":
            print("FAIL", o["name"], o["detail"][-300:])
    sys.exit(0 if res.wasSuccessful() else 1)
