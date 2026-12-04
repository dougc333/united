"""Load `ingest-record/1` records into Postgres + pgvector (vectors and BM25) and search them.

  python3 -m ingestion.indexing init   --dsn $DATABASE_URL
  python3 -m ingestion.indexing load   --records runs/<doc>/<run>/records.jsonl --dsn $DATABASE_URL [--embedder fake]
  python3 -m ingestion.indexing search "pregnancy RSV vaccine" --dsn $DATABASE_URL [--kind table] [--k 5]

Embedding happens here, never in the records file. Loading is idempotent: unchanged records (same
content_sha256 and embedding model) are skipped, changed ones are updated, and records of the same document
from an older run are deleted in the same transaction.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Iterable, Protocol

from . import records

DIM = 1024
TITAN_MODEL = "amazon.titan-embed-text-v2:0"
SCHEMA_SQL = Path(__file__).with_name("index_schema.sql")


# ---------------------------------------------------------------- embedders
class Embedder(Protocol):
    model: str
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class TitanEmbedder:
    """Bedrock Titan Text Embeddings v2, 1024 dimensions, normalised. One request per text (the API takes one)."""
    model = TITAN_MODEL

    def __init__(self, region: str | None = None, client: Any = None) -> None:
        if client is None:
            import boto3
            client = boto3.client("bedrock-runtime", region_name=region)
        self.client = client

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            body = json.dumps({"inputText": t, "dimensions": DIM, "normalize": True})
            resp = self.client.invoke_model(modelId=self.model, body=body, contentType="application/json",
                                            accept="application/json")
            out.append(json.loads(resp["body"].read())["embedding"])
        return out


class FakeEmbedder:
    """Deterministic hashed bag-of-words vectors. For tests and dry runs only; not semantic."""
    model = "fake-hash-1024"

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * DIM
            for w in re.findall(r"[a-z0-9]+", t.lower()):
                v[int(hashlib.sha256(w.encode()).hexdigest(), 16) % DIM] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out


# ---------------------------------------------------------------- stores
class IndexStore(Protocol):
    def existing(self, ids: list[str]) -> dict[str, tuple[str, str]]: ...   # id -> (content_sha256, embed_model)
    def upsert(self, rows: list[dict]) -> None: ...
    def retag(self, rows: list[dict]) -> None: ...       # unchanged text: refresh run/provenance, keep embedding
    def delete_stale(self, doc_id: str, run_id: str) -> int: ...


def vec_literal(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v) + "]"


class PgStore:
    """psycopg2 connection; load() runs inside one transaction."""
    def __init__(self, conn: Any) -> None:
        self.conn = conn

    def existing(self, ids):
        if not ids:
            return {}
        with self.conn.cursor() as cur:
            cur.execute("SELECT id, content_sha256, embed_model FROM ingest_records WHERE id = ANY(%s)", (ids,))
            return {r[0]: (r[1], r[2]) for r in cur.fetchall()}

    def upsert(self, rows):
        sql = """INSERT INTO ingest_records (id, doc_id, run_id, kind, page, text, content_sha256, embedding,
                    embed_model, doc, region, fields, artifacts, provenance, approved)
                 VALUES (%(id)s, %(doc_id)s, %(run_id)s, %(kind)s, %(page)s, %(text)s, %(content_sha256)s,
                    %(embedding)s::vector, %(embed_model)s, %(doc)s::jsonb, %(region)s::jsonb, %(fields)s::jsonb,
                    %(artifacts)s::jsonb, %(provenance)s::jsonb, %(approved)s)
                 ON CONFLICT (id) DO UPDATE SET run_id = EXCLUDED.run_id, kind = EXCLUDED.kind,
                    page = EXCLUDED.page, text = EXCLUDED.text, content_sha256 = EXCLUDED.content_sha256,
                    embedding = EXCLUDED.embedding, embed_model = EXCLUDED.embed_model, doc = EXCLUDED.doc,
                    region = EXCLUDED.region, fields = EXCLUDED.fields, artifacts = EXCLUDED.artifacts,
                    provenance = EXCLUDED.provenance, approved = EXCLUDED.approved, indexed_at = now()"""
        with self.conn.cursor() as cur:
            for r in rows:
                cur.execute(sql, {**r, "embedding": vec_literal(r["embedding"])})

    def retag(self, rows):
        with self.conn.cursor() as cur:
            for r in rows:
                cur.execute("""UPDATE ingest_records SET run_id = %(run_id)s, doc = %(doc)s::jsonb,
                               region = %(region)s::jsonb, fields = %(fields)s::jsonb, artifacts = %(artifacts)s::jsonb,
                               provenance = %(provenance)s::jsonb, approved = %(approved)s, indexed_at = now()
                               WHERE id = %(id)s""", r)

    def delete_stale(self, doc_id, run_id):
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM ingest_records WHERE doc_id = %s AND run_id <> %s", (doc_id, run_id))
            return cur.rowcount


class MemoryStore:
    """In-memory store with the same behaviour, for tests."""
    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}

    def existing(self, ids):
        return {i: (self.rows[i]["content_sha256"], self.rows[i]["embed_model"]) for i in ids if i in self.rows}

    def upsert(self, rows):
        for r in rows:
            self.rows[r["id"]] = r

    def retag(self, rows):
        for r in rows:
            self.rows[r["id"]].update({k: r[k] for k in ("run_id", "doc", "region", "fields", "artifacts",
                                                         "provenance", "approved")})

    def delete_stale(self, doc_id, run_id):
        gone = [i for i, r in self.rows.items() if r["doc_id"] == doc_id and r["run_id"] != run_id]
        for i in gone:
            del self.rows[i]
        return len(gone)


# ---------------------------------------------------------------- loading
def _row(rec: dict, vector: list[float], model: str) -> dict:
    prov = rec.get("provenance") or {}
    return {"id": rec["id"], "doc_id": rec["doc_id"], "run_id": prov["run_id"], "kind": rec["kind"],
            "page": rec["page"], "text": rec["text"], "content_sha256": rec["content_sha256"],
            "embedding": vector, "embed_model": model,
            "doc": json.dumps(rec.get("doc") or {}), "region": json.dumps(rec["region"]) if rec.get("region") else None,
            "fields": json.dumps(rec.get("fields") or {}), "artifacts": json.dumps(rec.get("artifacts") or {}),
            "provenance": json.dumps(prov), "approved": bool(prov.get("approved", False))}


def load_records(lines: Iterable[str], store: IndexStore, embedder: Embedder, *, batch: int = 32,
                 require_approved: bool = False) -> dict[str, int]:
    """Validate, skip unchanged, embed the rest in batches, upsert, then delete older runs of the same documents."""
    lines = [ln for ln in lines if ln.strip()]
    errors = records.validate_lines(lines)
    if errors:
        raise ValueError("records failed validation: " + "; ".join(errors[:5]))
    recs = [json.loads(ln) for ln in lines]
    if require_approved:
        unapproved = [r["id"] for r in recs if not (r.get("provenance") or {}).get("approved")]
        if unapproved:
            raise ValueError(f"{len(unapproved)} unapproved records, e.g. {unapproved[0]}")
    have = store.existing([r["id"] for r in recs])
    todo = [r for r in recs if have.get(r["id"]) != (r["content_sha256"], embedder.model)]
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        vectors = embedder.embed([r["text"] for r in chunk])
        store.upsert([_row(r, v, embedder.model) for r, v in zip(chunk, vectors)])
    # Unchanged records still belong to the new run; without this, delete_stale would remove them.
    kept = [r for r in recs if have.get(r["id"]) == (r["content_sha256"], embedder.model)]
    store.retag([_row(r, [], embedder.model) for r in kept])
    runs = {(r["doc_id"], r["provenance"]["run_id"]) for r in recs}
    deleted = sum(store.delete_stale(d, run) for d, run in runs)
    return {"records": len(recs), "embedded": len(todo), "skipped": len(recs) - len(todo), "deleted_stale": deleted}


# ---------------------------------------------------------------- search
BM25_SQL = """
WITH q AS (SELECT lexeme FROM unnest(to_tsvector('english', %(q)s))),
stats AS (SELECT count(*)::float AS n, coalesce(avg(n_terms), 1)::float AS avgdl FROM ingest_records),
df AS (SELECT t.lexeme, count(*)::float AS df FROM ingest_terms t JOIN q USING (lexeme) GROUP BY t.lexeme)
SELECT r.id, sum(ln(1 + (s.n - df.df + 0.5) / (df.df + 0.5))
                 * (t.tf * 2.2) / (t.tf + 1.2 * (0.25 + 0.75 * r.n_terms / s.avgdl))) AS score
FROM ingest_terms t
JOIN df USING (lexeme)
JOIN ingest_records r ON r.id = t.record_id
CROSS JOIN stats s
WHERE (%(kind)s::text IS NULL OR r.kind = %(kind)s) AND (%(doc_id)s::text IS NULL OR r.doc_id = %(doc_id)s)
GROUP BY r.id ORDER BY score DESC LIMIT %(k)s"""

VECTOR_SQL = """
SELECT id, 1 - (embedding <=> %(v)s::vector) AS score FROM ingest_records
WHERE (%(kind)s::text IS NULL OR kind = %(kind)s) AND (%(doc_id)s::text IS NULL OR doc_id = %(doc_id)s)
ORDER BY embedding <=> %(v)s::vector LIMIT %(k)s"""

FETCH_SQL = "SELECT id, kind, page, text, doc, fields, artifacts, provenance FROM ingest_records WHERE id = ANY(%s)"


def rrf(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Reciprocal rank fusion of several ranked id lists."""
    score: dict[str, float] = {}
    for ranking in rankings:
        for rank, rid in enumerate(ranking, 1):
            score[rid] = score.get(rid, 0.0) + 1.0 / (k + rank)
    return sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))


def search(conn: Any, embedder: Embedder, query: str, *, k: int = 5, kind: str | None = None,
           doc_id: str | None = None, pool: int = 50) -> list[dict]:
    """Hybrid search: BM25 and vector top-`pool` lists fused with RRF, then the top `k` records fetched."""
    params = {"q": query, "kind": kind, "doc_id": doc_id, "k": pool}
    with conn.cursor() as cur:
        cur.execute(BM25_SQL, params)
        bm25 = [r[0] for r in cur.fetchall()]
        cur.execute(VECTOR_SQL, {**params, "v": vec_literal(embedder.embed([query])[0])})
        vec = [r[0] for r in cur.fetchall()]
        fused = rrf([bm25, vec])[:k]
        if not fused:
            return []
        cur.execute(FETCH_SQL, ([i for i, _ in fused],))
        rows = {r[0]: r for r in cur.fetchall()}
    out = []
    for rid, score in fused:
        r = rows[rid]
        out.append({"id": rid, "score": score, "kind": r[1], "page": r[2], "text": r[3], "doc": r[4],
                    "fields": r[5], "artifacts": r[6], "provenance": r[7],
                    "in_bm25": rid in bm25, "in_vector": rid in vec})
    return out


# ---------------------------------------------------------------- CLI
def _embedder(name: str) -> Embedder:
    return FakeEmbedder() if name == "fake" else TitanEmbedder(region=os.environ.get("AWS_REGION"))


def _connect(dsn: str | None):
    import psycopg2
    dsn = dsn or os.environ.get("DATABASE_URL")
    if not dsn:
        raise SystemExit("pass --dsn or set DATABASE_URL")
    return psycopg2.connect(dsn)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("init", "load", "search"):
        p = sub.add_parser(name)
        p.add_argument("--dsn")
        if name != "init":
            p.add_argument("--embedder", choices=["titan", "fake"], default="titan")
    sub.choices["load"].add_argument("--records", type=Path, required=True)
    sub.choices["load"].add_argument("--require-approved", action="store_true")
    sub.choices["search"].add_argument("query")
    sub.choices["search"].add_argument("--k", type=int, default=5)
    sub.choices["search"].add_argument("--kind")
    sub.choices["search"].add_argument("--doc-id")
    a = ap.parse_args(argv)

    conn = _connect(a.dsn)
    try:
        if a.cmd == "init":
            with conn, conn.cursor() as cur:
                cur.execute(SCHEMA_SQL.read_text())
            print("schema applied")
        elif a.cmd == "load":
            lines = a.records.read_text(encoding="utf-8").splitlines()
            with conn:                                  # one transaction: commit on success, roll back on error
                stats = load_records(lines, PgStore(conn), _embedder(a.embedder), require_approved=a.require_approved)
            print(json.dumps(stats))
        else:
            for hit in search(conn, _embedder(a.embedder), a.query, k=a.k, kind=a.kind, doc_id=a.doc_id):
                src = "+".join(s for s, on in (("bm25", hit["in_bm25"]), ("vec", hit["in_vector"])) if on)
                print(f"{hit['score']:.4f} [{src}] p{hit['page']} {hit['kind']} {hit['id']}\n    {hit['text'][:160]!r}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
