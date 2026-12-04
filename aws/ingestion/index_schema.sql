-- Postgres + pgvector index for `ingest-record/1` records (see RECORD_FORMAT.md).
-- Independent of the older aws_rag tables (rag_*). Safe to re-run.
-- BM25 uses an inverted `ingest_terms` table (works on hosts without pg_search, e.g. Neon).

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS ingest_records (
    id              text PRIMARY KEY,               -- record id, deterministic
    doc_id          text NOT NULL,
    run_id          text NOT NULL,                  -- provenance.run_id
    kind            text NOT NULL,
    page            integer NOT NULL,
    text            text NOT NULL,
    content_sha256  text NOT NULL,
    embedding       vector(1024) NOT NULL,
    embed_model     text NOT NULL,
    doc             jsonb NOT NULL DEFAULT '{}'::jsonb,
    region          jsonb,
    fields          jsonb NOT NULL DEFAULT '{}'::jsonb,
    artifacts       jsonb NOT NULL DEFAULT '{}'::jsonb,
    provenance      jsonb NOT NULL DEFAULT '{}'::jsonb,
    approved        boolean NOT NULL DEFAULT false,
    tsv             tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    n_terms         integer GENERATED ALWAYS AS (length(text)) STORED,   -- document length for BM25
    indexed_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ingest_records_doc_idx  ON ingest_records (doc_id, run_id);
CREATE INDEX IF NOT EXISTS ingest_records_kind_idx ON ingest_records (kind, page);
CREATE INDEX IF NOT EXISTS ingest_records_tsv_idx  ON ingest_records USING gin (tsv);
CREATE INDEX IF NOT EXISTS ingest_records_vec_idx  ON ingest_records USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS ingest_terms (
    lexeme    text NOT NULL,
    record_id text NOT NULL REFERENCES ingest_records(id) ON DELETE CASCADE,
    tf        integer NOT NULL,
    PRIMARY KEY (lexeme, record_id)
);
CREATE INDEX IF NOT EXISTS ingest_terms_record_idx ON ingest_terms (record_id);

CREATE OR REPLACE FUNCTION ingest_terms_fill() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM ingest_terms WHERE record_id = NEW.id;
    INSERT INTO ingest_terms (lexeme, record_id, tf)
    SELECT u.lexeme, NEW.id, coalesce(array_length(u.positions, 1), 1)
    FROM unnest(NEW.tsv) AS u;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS ingest_terms_fill ON ingest_records;
CREATE TRIGGER ingest_terms_fill AFTER INSERT OR UPDATE OF text ON ingest_records
    FOR EACH ROW EXECUTE FUNCTION ingest_terms_fill();
