"""Tests for ingestion.indexing: loading semantics (in-memory store), RRF, SQL shape. No database needed."""
import hashlib
import json
import unittest

from ingestion import indexing, records

DOC = "a" * 64


def rec(page, kind, ordinal, text, run="run1", approved=True):
    return json.dumps({
        "schema": records.SCHEMA, "id": records.make_id(DOC, page, kind, ordinal), "doc_id": DOC, "kind": kind,
        "text": text, "page": page, "region": None, "doc": {"title": "T"}, "fields": {}, "artifacts": {},
        "provenance": {"run_id": run, "pipeline": "native_text", "approved": approved},
        "content_sha256": hashlib.sha256(text.encode()).hexdigest()})


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.store, self.emb = indexing.MemoryStore(), indexing.FakeEmbedder()
        self.lines = [rec(1, "text", 1, "RSV vaccine in pregnancy"), rec(2, "text", 1, "dental plan limits")]

    def test_first_load_embeds_everything(self):
        stats = indexing.load_records(self.lines, self.store, self.emb)
        self.assertEqual(stats, {"records": 2, "embedded": 2, "skipped": 0, "deleted_stale": 0})
        row = next(iter(self.store.rows.values()))
        self.assertEqual(len(row["embedding"]), indexing.DIM)

    def test_reload_skips_unchanged_and_updates_changed(self):
        indexing.load_records(self.lines, self.store, self.emb)
        lines = [self.lines[0], rec(2, "text", 1, "dental plan limits changed")]
        stats = indexing.load_records(lines, self.store, self.emb)
        self.assertEqual((stats["embedded"], stats["skipped"]), (1, 1))
        self.assertIn("changed", self.store.rows[records.make_id(DOC, 2, "text", 1)]["text"])

    def test_new_run_deletes_records_that_disappeared(self):
        indexing.load_records(self.lines, self.store, self.emb)
        stats = indexing.load_records([rec(1, "text", 1, "RSV vaccine in pregnancy", run="run2")], self.store, self.emb)
        self.assertEqual(stats, {"records": 1, "embedded": 0, "skipped": 1, "deleted_stale": 1})
        self.assertEqual(list(self.store.rows), [records.make_id(DOC, 1, "text", 1)])
        self.assertEqual(self.store.rows[records.make_id(DOC, 1, "text", 1)]["run_id"], "run2")

    def test_changed_embedding_model_reembeds(self):
        indexing.load_records(self.lines, self.store, self.emb)
        other = indexing.FakeEmbedder()
        other.model = "other-model"
        self.assertEqual(indexing.load_records(self.lines, self.store, other)["embedded"], 2)

    def test_invalid_records_are_rejected_before_anything_is_written(self):
        bad = json.loads(self.lines[0]); bad["content_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            indexing.load_records([json.dumps(bad)], self.store, self.emb)
        self.assertEqual(self.store.rows, {})

    def test_require_approved(self):
        with self.assertRaises(ValueError):
            indexing.load_records([rec(1, "text", 1, "x y", approved=False)], self.store, self.emb, require_approved=True)


class SearchPartsTests(unittest.TestCase):
    def test_rrf_prefers_ids_ranked_well_in_both_lists(self):
        fused = [i for i, _ in indexing.rrf([["a", "b", "c"], ["b", "c", "d"]])]
        self.assertEqual(fused[0], "b")
        self.assertEqual(set(fused), {"a", "b", "c", "d"})

    def test_fake_embedder_is_unit_length_and_deterministic(self):
        v1, v2 = indexing.FakeEmbedder().embed(["hello world", "hello world"])
        self.assertEqual(v1, v2)
        self.assertAlmostEqual(sum(x * x for x in v1), 1.0, places=6)

    def test_vector_literal(self):
        self.assertEqual(indexing.vec_literal([0.5, 1.0]), "[0.5,1]")

    def test_schema_file_matches_loader_columns(self):
        sql = indexing.SCHEMA_SQL.read_text()
        for col in ("embed_model", "content_sha256", "run_id", "approved", "tsv", "n_terms"):
            self.assertIn(col, sql)
        self.assertIn("vector(1024)", sql)
        self.assertIn("%(q)s", indexing.BM25_SQL)


if __name__ == "__main__":
    unittest.main()
