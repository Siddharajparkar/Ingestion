# Design note: ingestion (task 523)

## Flow
```mermaid
flowchart LR
  C[Corpus folder] --> L[load + manifest] --> P[parse sections] --> K[chunk ~400] --> T[tag access, product, canary]
  T --> E[embed 16 at a time] --> U[upsert kb.chunks] --> R[register kb.documents] --> Q[report]
  H[300 work orders] --> B[backend: deduplicate, resolved cases] --> U
  W[closed job in the backend] --> B
```

## What is stored (contract C2, backend `contracts/kb_chunks.md`)
| Table | Fields written |
|---|---|
| `kb.documents` | doc_id, doc_type, title, product_id, version, content_hash (sha256 of the file), blob_path (empty for a laptop run), acl_role, status |
| `kb.chunks` | chunk_id `doc:section:n`, doc_id, section_ref, chunk_text, embedding, content_hash, acl_role, product_id, index_status |
| `kb.ingestion_runs` | run_id, started_at, finished_at, status, counts, orphans |
| `kb.ingestion_errors` | run_id, stage, message |

`tsv` is filled by the database. `doc_type`: manual, sop, bulletin, resolved_case (lesson and image_case come from the backend).

## Choices
| Choice | Why | Rejected |
|---|---|---|
| One transaction per document | A half-loaded document is never searchable | One transaction for everything (one bad file loses all) |
| Chunk size counted as about 4 characters per token | No new package | `tiktoken` (exact, but a new dependency) |
| Manifest is a JSON file next to the corpus | No new package, easy to check by eye | YAML |
| Fake vectors refused for a non-local database | Fake vectors would silently break search | Trusting the operator |
| Embedding model fixed for the whole index | Query and document vectors must match | Mixing models |

Changing the embedding model means re-embedding every chunk (`run --force`), and the backend must change at the same time.

## Heading style and file formats (Phase 0, 13 Dec 2026)
All 24 documents are text PDFs (no scans), A4. `knowledge_base_metadata.json` lists them.

| Type | Count, pages | Section heading | Section names |
|---|---|---|---|
| Service manual | 8, 83 to 161 | bold 13 pt `14.1 Title`; chapter `Chapter 14 Title` bold 17 pt; 11.2 pt sub-headings stay inside | `14.1`; chapter opening text `14`; front matter `0` |
| SOP | 8, 3 to 4 | bold 11 pt `6. TITLE:` | `1` to `10`; the header box `0` |
| Service bulletin | 8, 3 | no numbers | `full` (the whole bulletin), `steps`, `parts`, `compliance` |

Things the parser has to remove: page headers and footers, the manuals' Contents pages, the large rotated `RESTRICTED`
watermark. Tables and warning boxes are boxes drawn with lines; each row becomes one line `cell | cell`.

**Parser limits, seen when checking pages (task 542)**
- Labels inside diagrams and flowcharts come out as loose lines. They stay, because they hold values and steps.
- A figure on the same page as a bulletin's steps ends up at the end of `steps`.
- Subscripts are read as plain digits (`SpO2`, `SF6`); the dataset list writes them small. Plain digits suit keyword search.

## Chunking (task 543, 14 Dec 2026)
Cut by meaning first, by size second. About 400 tokens (1,600 characters), 15% overlap.

| Data | Rule |
|---|---|
| Short section | one chunk |
| Fault record `Error X — ...` | one chunk each, never shared; no overlap between records |
| Long prose, numbered steps | whole lines; a wrapped sentence or step is not cut |
| Table | cut between rows; the first row is repeated |
| Warning (`⚠`, and the bulletins' precaution box) | repeated in every piece of its section |
| Every chunk | starts with `[document (product) \| section]` |

Overlap alone was rejected: it would mix one fault's fix into the next fault's chunk and leave warnings and table
headers behind. Semantic chunking was rejected: extra embedding cost, and the headings already mark the topics.

Limits: a section's warnings are repeated even on parts they were not written for. A precaution in another section
(an SOP's control plan) is not copied into the procedure's chunk. The backend's `get_section` returns one
chunk, so repeated lines are not stitched together. Work orders and photo captions are not cut here: the backend loads them.
