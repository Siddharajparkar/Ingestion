# Decisions and changes: ingestion pipeline

What was changed and why, in plain words. More detail: `ingestion_plan/14_WORK_LOG.md`.

**Rule:** this file is updated at the end of every build step that touches ingestion.

## Where things stand
Loads PDF documents, described by `knowledge_base_metadata.json`, into the application's PostgreSQL. Work is on the
branch `feature/local-e2e`, committed locally and not pushed. Not run on Azure.

## 16 December
- The pipeline with its tests, packaging and run guide: read, split into chunks, embed, store.

## 17 December
- The backend can run it at start: set `CORPUS_DIR` and keep this folder next to the backend (backend D-130).
- Tried with two made-up PDFs: both loaded; a second run skipped both; an engineer saw the public one, the lead both,
  a customer none.
- README, setup note and work log updated.

## Phase 1A (steps 1 and 2)
No ingestion change.

## K1: `add` command and text files (18 Dec)
- New `fieldserve-ingest add <file> --id --type --title --product [--access] [--doc-version]`: loads one file. The
  backend upload uses it, so uploads and the corpus folder are cut the same way (a test checks they are identical).
- The pipeline now also reads .md, .txt and .html (standard library only). Headings start sections; a WARNING line
  is repeated on every passage of its section, like warnings in a PDF.
- New lead-only access level (`lead`).

## K2: certificates, per-document results, other PDF layouts (18 Dec)
- Optional `required_certs` in the manifest and `--certs` on `add`; written to `kb.documents.required_certs`.
  A change of certificates reloads the document.
- The run record (`counts.documents`) has one line per document: loaded, unchanged or failed (step and reason).
  `missing_sections` and `orphans` are now filled.
- A manual or SOP PDF without our numbered headings is cut one section per page (`p1`, `p2`, ...) instead of failing.
  The corpus dry run is unchanged: 2,404 passages, 0 failures.
- `contracts/kb_tables.sql` now has `required_certs` (it was added by backend migration 0011).

## K3: remove and restore (18 Dec)
- New commands `fieldserve-ingest remove <id>` and `restore <id>`. A removed document has status `removed`; a folder
  run leaves it out (reported as `removed`), so it does not come back at the next start.

## K4: one embedder, `verify` (18 Dec)
- Each run record names its embedder and vector size. A load with another embedder is refused unless `--force`.
  An Azure run prints the token estimate before it starts.
- New `fieldserve-ingest verify`: checks passages, vectors, leak-check tokens, keyword index and the embedder.

## Not done yet
Certificate-based restriction of documents (Phase 1B), fictional manuals (Phase 2), loading your real documents.
See `../PHASE_BUILD_PLAN.md`.
