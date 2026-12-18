# Architecture

## 1. System context
The pipeline writes the knowledge; the backend reads it. They share only the database tables (contract C2).

```mermaid
flowchart LR
  M1["M1 laptop"] --> ING["Ingestion pipeline<br/>(command line)"]
  CORPUS["Corpus folder<br/>manuals, SOPs, bulletins"] --> ING
  ING -->|"text to vectors"| AOAI["Azure OpenAI<br/>embeddings, 1536"]
  ING -->|"ingest login, kb only"| PG[("Hosted PostgreSQL 16<br/>pgvector")]
  BE["FieldServe backend<br/>API, Copilot, worker"] -->|"hybrid search, app login"| PG
  BE -->|"same embedding model"| AOAI
  ENG["Engineer"] --> FE["Web app"] --> BE
```

## 2. Components
```mermaid
flowchart TB
  CLI["cli.py<br/>run, validate"] --> PIPE["pipeline.py<br/>orchestration"]
  CFG["config.py<br/>environment"] --> PIPE
  PIPE --> LOAD["loaders"] --> PARSE["parsers"] --> CHUNK["chunking"] --> TAG["tagging"] --> EMB["embedding"] --> STORE["store"]
  PIPE --> REP["reports"]
  EMB --> EPORT{{"Embedder interface"}}
  STORE --> VPORT{{"VectorStore interface"}}
  EPORT --> FAKE_E["Fake"]
  EPORT --> AZ["Azure OpenAI"]
  VPORT --> FAKE_V["Fake (memory)"]
  VPORT --> PGV["pgvector"]
```
Rules: a step only takes the output of the step before it. Only `store` talks to the database and only `embedding`
talks to Azure, so both can be replaced by a Fake in tests.

## 3. Where it runs
```mermaid
flowchart LR
  subgraph local["Phases 1 to 4: laptop only"]
    A["pipeline"] --> B[("local PostgreSQL<br/>pgserver")]
    A --> C["Fake embedder<br/>no cost"]
  end
  subgraph hosted["Phase 5: load the real data"]
    D["pipeline on laptop"] -->|"TLS, sslmode=require<br/>firewall allows the laptop"| E[("hosted PostgreSQL")]
    D -->|"HTTPS"| F["Azure OpenAI"]
  end
  local -->|"hardening checklist passed"| hosted
```
Nothing of the pipeline is deployed (decision D-087).

## 4. Security
```mermaid
flowchart TB
  subgraph logins["Database logins"]
    ADM["admin<br/>first setup only"]
    MIG["migrator<br/>creates tables"]
    INGL["ingest<br/>read and write kb only"]
    APP["app and worker<br/>read kb, write svc and app"]
  end
  ADM --> DB[("PostgreSQL")]
  MIG --> DB
  INGL -->|"kb.documents, kb.chunks, runs, errors"| DB
  APP -->|"row-level security by role"| DB
```
| Risk | Control |
|---|---|
| Restricted text shown to a customer | `acl_role` on every chunk, filter in the search query, row-level security, canary tokens |
| Leaked keys or connection strings | `.env` only; never logged |
| The pipeline damaging business data | the `ingest` login has no rights outside `kb` |
| Test vectors in the real database | the Fake embedder is refused for a non-local database |
| Documents published by mistake | no corpus files in the repo; make the GitHub repo private |
