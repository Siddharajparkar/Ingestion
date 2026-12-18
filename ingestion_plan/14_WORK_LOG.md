# Work log
Every step is written here as it happens, newest at the bottom. A new session continues from this file.

## Entry format
`### <date> | task <id> | <short title>` then: Did, Files, Checks, Problems, Commit, Next.

## Entries
### 13 Dec 2026 | planning | Plan folder and master prompt
- Did: plan documents, diagrams and specification; removed files of the old Azure AI Search plan (backup in
  `C:\Users\siddh\FieldSink_old_docs_backup\`, outside the repos).
- Files: `ingestion_plan/`, `README.md`, `RULES.md`.
- Checks: links between the documents resolve; diagrams not rendered; no code written yet.
- Problems: dataset folder not found on this laptop; four open decisions (see `09_DEPENDENCIES.md`).
- Next: answer the open questions, then task 540.

### 13 Dec 2026 | orientation | Read plan and code, got the dataset and M1's answers
- Did: read the plan, both repos and the dataset folders; recorded M1's answers and the approved packages. No code.
- Files: `ingestion_plan/09_DEPENDENCIES.md`, this log; backend `team/DECISIONS.md` (D-088).
- Data (inside this repo's folder, not committed, excluded in `.git/info/exclude`):
  `Synthetic_Field_Service_Documents/` (24 PDFs and `knowledge_base_metadata.json`),
  `fieldserve_synthetic_data_final/` (README, `integrity_check.py`, users, settings, 10 photos).
- Found: cited bulletins use section_ref `full`; the 8 models are 4 product families, not only X-ray scanners;
  `pyproject.toml` and CI allow only Python 3.12; the dataset folder lacks `generator/`, `json/`, `csv/svc`,
  `csv/kb`, `eval/` and `schema/` that its README lists.
- Checks: no tests run (no code changed).
- Next: M1's "go", then 540 and 165.

### 13 Dec 2026 | decisions | Access rules corrected, full dataset received
- Did: recorded M1's correction: restricted bulletins go to certified engineers and service leads (not lead-only);
  customers get no documents. Added BD-5. No code.
- Files: `ingestion_plan/07_TASKS.md`, `09_DEPENDENCIES.md`, this log; backend `team/DECISIONS.md` (D-089).
- Data: `fieldserve_synthetic_data_final/` is now complete (369 files), including `csv/kb/document_acl.csv` and
  `document_sections.csv` (1,451 sections, a check for the parser).
- Found: the backend has no certification tables or check.
- Next: M1 approves the BD-5 approach and says "go" for 540 and 165.

### 13 Dec 2026 | task 540 | M1 said "go"; project base built
- Did: M1 approved starting 540 then 165, and the BD-5 approach. Built settings, the command line (`validate`,
  `run --dry-run`), pinned packages with `uv.lock`, CI, `.python-version`; removed `tests/test_smoke.py` (its check
  moved into `tests/test_cli.py`).
- Files: see `15_IMPLEMENTATION_NOTES.md`, task 540.
- Commands: `uv sync`, `uv run ruff check .`, `uv run pytest -q`,
  `uv run fieldserve-ingest run --dry-run --corpus Synthetic_Field_Service_Documents`
- Checks: ruff clean; 11 tests passed; dry run listed 24 PDFs, exit 0, nothing written.
- Problems: none. CI not run on GitHub (not pushed).
- Commit: "FSA-540: ...". Next: 165.

### 13 Dec 2026 | task 165 | Ports, fake store, pgvector store
- Did: see `15_IMPLEMENTATION_NOTES.md`, task 165. Removed `contracts/index_schema.json` (old Azure AI Search).
  `validate` now checks the database. Corrected the plan: bulletins use section_ref `full`; four product families.
- Commands: `uv run ruff check .`, `uv run pytest -q`
- Checks: ruff clean; all tests passed on the fake and on PostgreSQL; one-off check against the backend's real
  migrations with the `ingest` login passed.
- Problems: (1) the backend's `alembic upgrade head` failed as `migrator`: "permission denied for database"
  (`CREATE SCHEMA IF NOT EXISTS` in migration 0001 needs the CREATE right, which `scripts/db_init.py` does not give).
  For the one-off check the right was granted by hand. Backend not changed; recorded under BD-3, waiting for M1.
  (2) two lines were too long for ruff: fixed.
- Commit: "FSA-165: ...". Next: 541 (manifest), then 542 (parser).

### 13 Dec 2026 | task BD-3 (first part) | Backend: migrator may create schemas
- Did: M1 approved the fix. Added the test first and saw it fail with "permission denied for database", then added the
  grant to `scripts/db_init.py`.
- Files (backend): `scripts/db_init.py`, `tests/integration/test_database.py`, `team/DECISIONS.md` (D-092),
  `team/CHANGELOG.md` (CL-015).
- Commands: `uv run pytest -q`, `uv run ruff check .`
- Checks: 422 backend tests passed, 3 skipped; ruff clean after one fix.
- Problems: ruff flagged two nested `with` statements in the new test: combined.
- Commit: "FSA-BD-3: ..." in both repos. Next: Phase 0 and task 541, after M1's "go".

### 13 Dec 2026 | task 0.1, 0.2 | Phase 0: looked at all 24 documents
- Did: measured fonts, headings, headers, footers and tables with `pdfplumber` (one-off scripts in the session's
  temporary folder, not committed); compared with `csv/kb/document_sections.csv`. Heading style written into
  `05_DESIGN_NOTE.md`. All open decisions have answers (D-088, D-089).
- Found: manuals hold 1,342 numbered sections; the dataset list has 1,339 of them (it misses three in the two HI-SCAN
  manuals, for example 16.18). Bulletins have four sections in the dataset: `full`, `steps`, `parts`, `compliance`
  (not only `full`). The generator code shows this.
- Commit: "FSA-0.1: ...". Next: task 541.

### 13 Dec 2026 | task 541 | Document list
- Did: see `15_IMPLEMENTATION_NOTES.md`, task 541.
- Commands: `uv run ruff check .`, `uv run pytest -q`,
  `uv run fieldserve-ingest run --dry-run --corpus Synthetic_Field_Service_Documents`
- Checks: all tests passed; real folder gave 24 documents (8 manuals, 8 SOPs, 8 bulletins; 4 restricted, 20 engineer).
- Problems: one test passed `doc_id` twice (fixed in the test); one line too long for ruff.
- Commit: "FSA-541: ...". Next: 542 (parser).

### 14 Dec 2026 | task 542 | PDF parser
- Did: see `15_IMPLEMENTATION_NOTES.md`, task 542. A first session built it and stopped during the page check; this one
  finished the check, fixed the SOP footer and recorded it.
- Commands: `uv run ruff check .`, `uv run pytest -q` (with `CORPUS_DIR` and `DATASET_DIR`)
- Checks: ruff clean; 69 tests passed, including the real documents.
- Problems: SOP approval footers were in section text (fixed, test added first and seen failing).
- Commit: "FSA-542: ...". Next: 543 (chunker), after M1's "go".

### 14 Dec 2026 | task 543 | Chunker
- Did: M1 asked to harden the chunking; see `15_IMPLEMENTATION_NOTES.md`, task 543.
- Commands: `uv run ruff check .`, `uv run pytest -q` (with `CORPUS_DIR` and `DATASET_DIR`),
  `uv run fieldserve-ingest run --dry-run --corpus Synthetic_Field_Service_Documents`
- Checks: ruff clean; 82 tests passed; dry run: 24 documents, 2,390 chunks, 0 failed.
- Problems: found on real data and fixed: `steps` lacked the bulletin's precaution; wrapped log codes; a table header
  missing from later pieces. The backend repo could not be read at first; after `/add-dir` the decision was
  recorded as D-095 with changelog CL-018.
- Decision to log (D-095): chunks are cut by fault record and whole lines, about 400 tokens, 15% overlap; each starts
  with document, product and section; section warnings and table first rows are repeated. Why: a fix must never mix
  with another fault's, and a warning must travel with its steps. Affects M1, M3 (retrieval, citations).
- Commit: "FSA-543: ...". Next: 549 (tags), then 544.

### 14 Dec 2026 | task 549 | Access, product and canary tags
- Did: see `15_IMPLEMENTATION_NOTES.md`, task 549. Decision D-096 in the backend.
- Commands: `uv run ruff check .`, `uv run pytest -q` (with `CORPUS_DIR` and `DATASET_DIR`); one-off leak check
  (scripts in the session's temporary folder, not committed).
- Checks: ruff clean; 90 tests passed; leak check passed.
- Problems: NUL characters in the parsed text stopped the first load (fixed in the parser, with a test).
- Commit: "FSA-549: ...". Next: 544 (embedding step), after M1's "go".

### 15 Dec 2026 | task 544 | Embedding step
- Did: see `15_IMPLEMENTATION_NOTES.md`, task 544.
- Commands: `uv run ruff check .`, `uv run pytest -q` (with `CORPUS_DIR` and `DATASET_DIR`)
- Checks: ruff clean; 103 tests passed, 1 skipped (the paid one); 2,404 chunks embedded with the Fake.
- Problems: openai 3.60 uses `httpx2`, not `httpx` (test fixed; no new package).
- Commit: "FSA-544: ...". Next: 545 (upsert and register).

### 16 Dec 2026 | task 545 | Pipeline, upsert and register
- Did: `ingest/pipeline.py` joins parse, chunk, tag, embed and write for each document; `run` in the CLI now loads (new
  option `--force`); `RunReport` got a `failures` list ("doc (stage): reason").
- Commands: `uv run ruff check .`, `uv run pytest -q` (Python 3.12, with pgserver: the same tests ran on the Fake store and on PostgreSQL).
- Checks: ruff clean; 121 tests passed, 5 skipped (paid or real-corpus).
- Problems: none. Known gap: a changed manifest label (access role, product) with an unchanged file is skipped; use `--force`.
- Next: 547 (only changed documents: the skip is already in, 547 needs the label check), 548, 672.

## 16 Dec 2026 (later): tasks 547, 548, 672, 600
- **547 Only changed documents:** a document is skipped only when its file hash AND its manifest labels (type, title, product, access role, revision) are unchanged. New store method `document_stamp` (Fake and PostgreSQL) and `stamp()` in `ingest/providers/interface.py`. `--doc <id>` (one document) already existed and is tested.
- **548 Tests:** the parser, chunker, tagging, store and pipeline tests exist; added tests for changed labels and one-document mode. Running twice changes nothing (tested on Fake and PostgreSQL).
- **672 Contract tests:** `tests/test_contract.py` reads the pinned C2 block (`contracts/kb_chunks.md`) and checks the chunk id rule, vector size, required fields and the pinned tables. The pinned copy was brought to 2.1.0 (it only differed in the version). The backend has the matching test.
- **600 Package:** `tests/test_package.py`; the wheel builds with `uv build` and holds only `ingest/`; command `fieldserve-ingest`. Nothing is published or deployed.
- Still open: 546 and 601 (need the hosted database, task 101).

## 17 Dec 2026 | backend start runs ingestion
- Did: the backend's `python -m app` runs `fieldserve-ingest run` when `CORPUS_DIR` is set (backend `scripts/localdb.py`).
- Checked: a made-up two-document corpus into the application database: loaded 2, second run skipped 2; backend search
  showed the public one to the engineer and both to the lead. 137 tests passed, 5 skipped.
- Not checked: the real document set on this database, and Azure embeddings.
