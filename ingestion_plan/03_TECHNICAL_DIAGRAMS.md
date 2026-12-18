# Technical diagrams

## 1. Pipeline for one run
```mermaid
flowchart TD
  S(["fieldserve-ingest run"]) --> V{"manifest and settings valid?"}
  V -- no --> STOP(["stop, nothing written"])
  V -- yes --> LOCK["take the run lock, create run record"]
  LOCK --> NEXT{"next document?"}
  NEXT -- no --> REP["report: counts, orphans, sections"] --> END(["exit code"])
  NEXT -- yes --> SAME{"same file hash and tags?"}
  SAME -- yes --> SKIP["skip"] --> NEXT
  SAME -- no --> P["parse into sections"] --> C["chunk"] --> T["tag"] --> E["embed, 16 per call"]
  P -- error --> ERR["log error, keep old version"]
  E -- error after retries --> ERR
  E --> TX["one transaction: upsert chunks, delete stale, upsert document"]
  TX -- error --> ERR
  TX --> NEXT
  ERR --> NEXT
```

## 2. Sequence for one changed document
```mermaid
sequenceDiagram
  participant CLI
  participant P as pipeline
  participant DB as PostgreSQL
  participant AI as Azure OpenAI
  CLI->>P: run --doc ID
  P->>DB: read content_hash of the document
  DB-->>P: old hash
  P->>P: parse, chunk, tag
  P->>AI: embed texts, 16 at a time
  AI-->>P: vectors
  P->>DB: BEGIN
  P->>DB: upsert kb.documents
  P->>DB: upsert kb.chunks
  P->>DB: delete chunks of this document that no longer exist
  P->>DB: COMMIT
  P->>DB: write run record
  P-->>CLI: report
```

## 3. Data model (`kb` schema)
```mermaid
erDiagram
  documents ||--o{ chunks : has
  ingestion_runs ||--o{ ingestion_errors : logs
  documents {
    text doc_id PK
    text doc_type
    text title
    text product_id
    text version
    text content_hash
    text blob_path
    text acl_role
    text status
  }
  chunks {
    text chunk_id PK
    text doc_id FK
    text section_ref
    text chunk_text
    vector embedding
    tsvector tsv
    text content_hash
    text acl_role
    text product_id
    text index_status
  }
  ingestion_runs {
    text run_id PK
    timestamptz started_at
    timestamptz finished_at
    text status
    jsonb counts
    int orphans
  }
  ingestion_errors {
    text error_id PK
    text run_id FK
    text stage
    text message
    timestamptz at
  }
```
Indexes: HNSW (cosine) on `embedding`, GIN on `tsv`.

## 4. Life of a document
```mermaid
stateDiagram-v2
  [*] --> active: first load
  active --> active: unchanged, skipped
  active --> active: changed, chunks replaced
  active --> inactive: removed with --deactivate-missing
  inactive --> active: file is back
```
An `inactive` document is never returned by search.

## 5. From a section to chunks
```mermaid
flowchart LR
  S["section 14.1<br/>about 900 tokens"] --> C0["SD-SM-X:14.1:0<br/>tokens 1 to 400"]
  S --> C1["SD-SM-X:14.1:1<br/>tokens 341 to 740"]
  S --> C2["SD-SM-X:14.1:2<br/>tokens 681 to 900"]
```
The overlap is 15 % (60 tokens). A chunk never crosses a section, and tables and warning boxes are not cut in half
when they fit in one chunk.

## 6. How the backend searches what we load
```mermaid
flowchart LR
  Q["question"] --> RW["rewrite"] --> EMB["embed"]
  EMB --> SQL["one SQL query"]
  RW --> SQL
  SQL --> KW["keyword list, tsv, 50"]
  SQL --> VEC["vector list, cosine, 50"]
  KW --> RRF["rank fusion"]
  VEC --> RRF
  RRF --> TOP["top 8, keep 4"] --> ANS["answer with citations"]
  ACL["access filter: active document and role"] --> SQL
```

## 7. Who may read a chunk
```mermaid
flowchart TD
  R["caller role"] --> S{"lead, admin or system?"}
  S -- yes --> OK(["may read"])
  S -- no --> P{"chunk is public, or acl_role equals the caller role?"}
  P -- yes --> OK
  P -- no --> NO(["hidden"])
```

## 8. Past work orders become cases (backend step BD-1)
```mermaid
flowchart LR
  WO["300 work orders"] --> F{"has cause and fix?"}
  F -- no --> X["skip maintenance visits"]
  F -- yes --> D{"same fingerprint or very similar?"}
  D -- yes --> L["count on the existing case"]
  D -- no --> N["new resolved case"] --> PUB["publish to kb as resolved_case"]
```

## 9. Order of work
```mermaid
flowchart LR
  P0["0 look at data"] --> P2
  P1["1 base: 540, 165"] --> P2["2 read and cut: 541, 542, 543, 549"]
  P2 --> P3["3 embed and store: 544, 545, 547"]
  P3 --> P4["4 prove and harden: 548, 672, 600"]
  P4 --> P5["5 hosted load: 546, 601"]
  D1["dataset folder"] --> P0
  D2["hosted database"] --> P5
  D3["embedding deployment"] --> P5
  BD["backend BD-1 to BD-4"] --> P5
```
