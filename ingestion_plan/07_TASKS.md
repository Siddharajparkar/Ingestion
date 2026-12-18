# Task tracker
Statuses: To Do, In Progress, In Review, Done. Update this table with each commit; the team's SSOT (backend repo,
`team/SSOT.md`) is updated too.

| Task | Phase | What | Needs | Status |
|---|---|---|---|---|
| 0.1 | 0 | Look at the dataset files | dataset folder | Done |
| 0.2 | 0 | Answer the open decisions | M1 | Done |
| 540 | 1 | Project base, CLI, CI | - | In Review |
| 165 | 1 | Interfaces, Fake and pgvector stores | 540 | In Review |
| 541 | 2 | Loader and manifest | 540 | Done |
| 542 | 2 | Parser | 0.1, 541 | Done |
| 543 | 2 | Chunker | 542 | Done |
| 549 | 2 | Access, product, canary tags | 543, decision A | Done |
| 544 | 3 | Embedding step | 165, 543 | Done |
| 545 | 3 | Upsert and register | 544 | In Review |
| 547 | 3 | Only changed documents | 545 | In Review |
| 523 | 3 | Design note and duplicate rule final | 545 | In Progress |
| 548 | 4 | Tests | 545 | In Review |
| 672 | 4 | Contract tests | 545 | In Review |
| 600 | 4 | Package (no deployment) | 547 | In Review |
| BD-1 | 5 | Backend: load history cases | decision C | To Do |
| BD-2 | 5 | Backend: `ingest_run` must not report done | - | Done (K1, 18 Dec) |
| BD-3, BD-4 | 5 | Hosted database set up, same embedding model | M5 | To Do |
| 546 | 5 | Load all data, validation report | 545, hosted database | To Do |
| 601 | 5 | 5 sample questions on the hosted data | 546 | In Progress: done on the local copy (60 questions, K4 and K10); hosted run waits for 546 |
| BD-5 | 5 | Backend: certified engineers may read restricted documents | 165, design approval | Done (K2, 18 Dec) |

## Knowledge, RAG and learning build (K1 to K12, 18 Dec)
Built and tested on the laptop with the fake AI. Nothing calls Azure yet.

| Step | What | Repos | Status |
|---|---|---|---|
| K1 | One pipeline for folder and upload (`fieldserve-ingest add`, text parser) | I, B, F | Done |
| K2 | PDF upload, run status per document, Retry, certificates | I, B, F | Done |
| K3 | Replace, remove, restore; dependent learned cases marked stale | I, B, F | Done |
| K4 | Same-embedder check, cost estimate, `verify`, retrieval baseline | I, B | Done |
| K5 | Probation by evidence, settings on the lead screen | B | Done |
| K6 | Lessons in Approvals, approved lessons shown as known pitfalls | B, F | Done |
| K7 | Chat: fault codes from the catalogue, fault suggestion, machine by model and site | B | Done |
| K8 | Chat: status answers, guardrails, works without a model | B | Done |
| K9 | Copilot tiers (proven fix first), one embedding, time limit, retries | B, F | Done |
| K10 | Harness (citations, out of scope, time per tier) and guardrail tests | B | Done |
| K11 | Reranker slot; rules reranker on (top 3: 60% to 85%) | B | Done |
| K12 | Circuit breaker, suggestions that never decide, Learning page, autonomy tests | B, F | Done |
| A1, A2 | Azure embedder and models, Azure AI Vision | - | Not in scope (not approved) |

