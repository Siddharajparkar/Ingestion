# C2: `kb.chunks` table contract

**Version:** 2.1.0

**Owner:** M1 (retrieval and ingestion). Approves a change: M1 + any backend consumer.
**Source of truth:** this file and the migrations `0002_kb_pgvector` (table) and `0004_row_level_security` (access). The ingestion repo keeps a pinned read-only copy.

Knowledge chunks live in PostgreSQL (decision D-019). One chunk is one row of `kb.chunks`, pointing to its document in `kb.documents`.
Search runs in one SQL query: full-text rank (`tsv`, GIN index) and vector rank (`embedding`, HNSW index, cosine), merged by rank fusion in code.
Access is filtered in the same query by `acl_role` and by the document being active, and row-level security repeats the filter (a second guard).

## Rules
- Chunk id: `doc:section:chunk` (example `man-x100:4.2:0`). Re-running ingestion with the same id replaces the row: nothing changes.
- `embedding` has **1,536 numbers** (M1's choice on Day 1; larger models need a reduced size or `halfvec`, the index limit is 2,000).
- A candidate case or lesson is never a chunk until it passes the automatic gates.
- Vectors live only in `kb.chunks.embedding`. No other vector column without M1.
- `doc_type` values: `manual`, `sop`, `bulletin`, `resolved_case`, `lesson`, `image_case`.
- The ingestion login (`ingest`) writes `kb.*`. The API logins only read it.

## Machine-readable block (the tests and the version check read this)
```json
{
  "$comment": "Contract C2. PostgreSQL knowledge chunks shared by the backend and ingestion repo.",
  "contract_id": "C2",
  "version": "2.1.0",
  "storage": {
    "engine": "PostgreSQL",
    "extension": "vector",
    "minimum_version": 16
  },
  "table": "kb.chunks",
  "chunk_id": {
    "format": "doc:section:chunk",
    "pattern": "^[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+:[0-9]+$",
    "example": "man-x100:4.2:0"
  },
  "columns": {
    "chunk_id": {
      "type": "text",
      "key": true,
      "nullable": false
    },
    "doc_id": {
      "type": "text",
      "references": "kb.documents.doc_id",
      "nullable": false
    },
    "section_ref": {
      "type": "text"
    },
    "chunk_text": {
      "type": "text"
    },
    "embedding": {
      "type": "vector(1536)",
      "nullable": true
    },
    "tsv": {
      "type": "tsvector",
      "generated_from": "chunk_text"
    },
    "content_hash": {
      "type": "text"
    },
    "acl_role": {
      "type": "text"
    },
    "product_id": {
      "type": "text"
    },
    "index_status": {
      "type": "text"
    }
  },
  "ingestion_required_fields": [
    "chunk_id",
    "doc_id",
    "section_ref",
    "chunk_text",
    "embedding",
    "content_hash",
    "acl_role",
    "product_id"
  ],
  "indexes": [
    {
      "name": "ix_kb_chunks_embedding_hnsw",
      "method": "hnsw",
      "column": "embedding",
      "operator_class": "vector_cosine_ops"
    },
    {
      "name": "ix_kb_chunks_tsv_gin",
      "method": "gin",
      "column": "tsv"
    }
  ],
  "doc_types": [
    "manual",
    "sop",
    "bulletin",
    "resolved_case",
    "lesson",
    "image_case"
  ]
}
```
