-- Pinned copy of the kb tables (contract C2 2.0.0): backend migrations 0001 and 0002.
-- Used by the tests only. The backend's migrations create the real tables.
-- Row-level security and logins (migration 0004, db_init.py) are not copied.
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE SCHEMA IF NOT EXISTS kb;

CREATE TABLE kb.documents (
    doc_id text PRIMARY KEY,
    doc_type text NOT NULL,
    title text,
    product_id text,
    version text,
    content_hash text,
    blob_path text,
    acl_role text,
    status text NOT NULL DEFAULT 'active',
    required_certs text  -- backend migration 0011: certificates for a restricted document
);

CREATE TABLE kb.chunks (
    chunk_id text PRIMARY KEY,
    doc_id text NOT NULL REFERENCES kb.documents (doc_id),
    section_ref text,
    content_hash text,
    acl_role text,
    product_id text,
    index_status text,
    chunk_text text,
    embedding public.vector(1536),
    tsv tsvector GENERATED ALWAYS AS
        (to_tsvector('simple'::regconfig, coalesce(chunk_text, ''))) STORED
);
CREATE INDEX ix_kb_chunks_embedding_hnsw ON kb.chunks USING hnsw (embedding public.vector_cosine_ops);
CREATE INDEX ix_kb_chunks_tsv_gin ON kb.chunks USING gin (tsv);

CREATE TABLE kb.ingestion_runs (
    run_id text PRIMARY KEY,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    status text NOT NULL DEFAULT 'running',
    counts jsonb,
    orphans integer
);

CREATE TABLE kb.ingestion_errors (
    error_id text PRIMARY KEY,
    run_id text NOT NULL REFERENCES kb.ingestion_runs (run_id),
    stage text,
    message text,
    at timestamptz NOT NULL DEFAULT now()
);
