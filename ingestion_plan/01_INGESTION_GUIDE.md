# Ingestion guide

**Owner:** M1. **Written:** 13 Dec 2026. **Deadline of the project:** 20 Dec 2026.

## 1. Goal
Load the knowledge base into the hosted PostgreSQL database so that the backend answers from it with correct citations.
The pipeline is **not deployed**: it runs from M1's laptop, first against a local database, then against the hosted one.

## 2. What stays and what changed
The plan is the same hybrid pipeline: each chunk is searchable by keywords and by meaning. Only the stack changed.

| | Old plan | Now (decision D-019) |
|---|---|---|
| Vector store | Azure AI Search index | PostgreSQL 16 + pgvector, table `kb.chunks` |
| Keyword search | Azure AI Search (BM25) | PostgreSQL full-text column `tsv` (generated) |
| Document register | `kb.documents` | `kb.documents` (unchanged) |
| Embeddings | Azure OpenAI | Azure OpenAI, 1536 numbers (unchanged) |
| Runs as | Container Apps job | a command on the laptop |
| Python | 3.12 only | 3.11 or newer |

## 3. Pipeline

| Step | Folder | In -> Out | Fails how |
|---|---|---|---|
| load | `ingest/loaders` | corpus folder -> manifest: one entry per file with doc_id, doc_type, title, product_id, acl_role, version, sha256 | a file with no manifest data stops the run before anything is written |
| parse | `ingest/parsers` | file -> sections (`section_ref`, title, pages, text; tables and warning boxes kept) | a file that cannot be read is logged and skipped; the others continue |
| chunk | `ingest/chunking` | section -> pieces of about 400 tokens, 15 % overlap, never across sections | an empty section produces no chunk and is reported |
| tag | `ingest/tagging` | piece -> + acl_role, product_id, canary for restricted text | an unknown access label stops that document (never defaults to public) |
| embed | `ingest/embedding` | 16 texts -> 16 vectors of 1536 numbers | retry with backoff; then the document fails and nothing of it is written |
| upsert | `ingest/store` | chunks -> `kb.chunks`; old chunks of that document removed | one database transaction per document |
| register | `ingest/store` | document -> `kb.documents`; run -> `kb.ingestion_runs`, `kb.ingestion_errors` | same transaction |
| report | `ingest/reports` | counts, orphans, missing sections, spot searches | exit code is not 0 when something failed |

## 4. The data (dataset `fieldserve_synthetic_data_v3`)
Known from the seed fixtures the team built from it (the raw folder is not on this laptop yet):
- 8 product models in 4 families (baggage X-ray, cargo scanners, patient monitors, trace detectors), 8 service
  manuals, 8 SOPs, 8 service bulletins.
- The catalogue cites **161 (document, section) pairs**, for example `SD-SM-60402ISHR-EN` section `14.1`. Ingestion must
  produce exactly these `doc_id` and `section_ref` values. This is the main test of the parser.
- Access labels are `public` and `restricted` (4 bulletins are restricted).
- 300 historical work orders (262 corrective) with cause and fix.
- `product_id` = the model id (for example `HI-SCAN-6040-2IS-HR`).

**Not yet known:** the file format of the documents (PDF is expected) and their layout. Check this first (Phase 1).

## 5. Phases
Each task: build, test good and bad case, update this table, commit.

### Phase 0: look at the data (before parser code)
| # | Do | Done when |
|---|---|---|
| 0.1 | Get the dataset folder; list the files, formats, page counts; open 2 manuals, 1 SOP, 1 bulletin | Format and heading style written into `05_DESIGN_NOTE.md` |
| 0.2 | Confirm the open decisions in `09_DEPENDENCIES.md` | Each has an answer |

### Phase 1: base
| Task | Do | Files | Done when |
|---|---|---|---|
| 540 | Python >= 3.11, `uv`, pinned packages, config from env, CLI `run`, `run --doc`, `run --dry-run`, `validate`, CI | `pyproject.toml`, `ingest/config.py`, `ingest/cli.py`, `.github/workflows/ci.yml` | `ingest run --dry-run` works with fakes and writes nothing |
| 165 | Embedder and VectorStore interfaces; Fake and pgvector stores | `ingest/providers/`, `ingest/store/` | Same test passes for Fake and pgvector on a local database |

### Phase 2: read and cut
| Task | Do | Files | Done when |
|---|---|---|---|
| 541 | Loader and manifest | `ingest/loaders/` | Every corpus file appears once with its access role |
| 542 | Parser (`pdfplumber`, approved) | `ingest/parsers/` | All 161 cited sections are found; 10 checked by hand |
| 543 | Chunker | `ingest/chunking/` | No chunk crosses a section; overlap proven by a test |
| 549 | Access, product and canary tagging | `ingest/tagging/` | A customer-role search never returns a canary |

### Phase 3: embed and store
| Task | Do | Files | Done when |
|---|---|---|---|
| 544 | Batches of 16, retry, Azure and Fake embedder | `ingest/embedding/`, `ingest/providers/azure.py` | Azure and Fake give the same chunk ids |
| 545 | Upsert, remove stale chunks, register documents and runs | `ingest/pipeline.py` (the writes are in `ingest/providers/pgvector.py`, task 165) | Running twice changes nothing |
| 547 | Only changed documents; one document by id | `ingest/pipeline.py` | A changed document is re-indexed; others are skipped |
| 523 | Finish the design note and duplicate rule with what was built | `docs/` | M2 and M3 have read them |

### Phase 4: prove and harden (local)
| Task | Do | Done when |
|---|---|---|
| 548 | Parser, chunker, idempotency, Fake/Azure parity tests | All pass locally and in CI |
| 672 | Contract test: table, columns and chunk id match the backend | A schema change breaks a test |
| 600 (reduced) | Installable package with the `fieldserve-ingest` command. **No deployment** | `uv run fieldserve-ingest --help` works on a clean checkout |
| -- | Full local run with the real documents (Fake embedder), then `12_HARDENING.md` | Every box ticked |

### Phase 5: load the hosted database (`13_HOSTED_INGESTION.md`)
| Task | Do | Done when |
|---|---|---|
| 546 | Run all documents; load history cases (backend step, see DEPENDENCIES) | Report: 0 orphans, 161 of 161 sections, 10 spot searches right |
| 601 | Ask the backend 5 sample questions against the hosted database | 5 answers with correct citations |

## 6. Done means
Tests pass, a re-run changes nothing, no orphans, no secrets, docs updated, decision logged.
