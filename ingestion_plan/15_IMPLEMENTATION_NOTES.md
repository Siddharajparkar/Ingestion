# Implementation notes
How each task was built, in simple words, so it can be understood later. One section per task. Dates and commands are
in the [work log](14_WORK_LOG.md); decisions are in the backend's `team/DECISIONS.md`.

## Task 540: project base (13 Dec 2026)
**What it gives you:** a command, `fieldserve-ingest`, that reads settings and can do a dry run.

| File | What it does |
|---|---|
| `pyproject.toml`, `uv.lock` | packages with exact versions; the `fieldserve-ingest` command |
| `.python-version` | use Python 3.11 (the local test database needs a version below 3.13) |
| `ingest/config.py` | reads `.env` and environment variables into `Settings`; checks them |
| `ingest/cli.py` | the commands `validate` and `run --dry-run`; exit codes |
| `tests/test_cli.py` | good and bad cases |
| `.github/workflows/ci.yml` | on GitHub: install from the lock file, ruff, tests, on Python 3.11 and 3.12 |

**How a dry run works:** `cli.main` -> `load_settings` -> list the PDF files under the corpus folder -> print them.
It opens no database and calls no paid service.

**Choices**
- The `.env` file is read by about 20 lines of our own, so no extra package is needed.
- A real environment variable wins over `.env`.
- The database address holds a password, so `Settings` never prints it, and error messages hold names, not values.
- `run` without `--dry-run` stops with exit code 2 until loading is built: it must not look like it worked.

**Try it**
```
uv sync
uv run pytest -q
uv run fieldserve-ingest run --dry-run --corpus Synthetic_Field_Service_Documents
```
**Not done yet:** parsing and token estimate in the dry run (542, 543); CI has not run on GitHub (nothing is pushed).

## Task 165: interfaces, fake store and pgvector store (13 Dec 2026)
**What it gives you:** the pipeline can write documents into PostgreSQL, or into memory for tests, the same way.

| File | What it does |
|---|---|
| `ingest/models.py` | `DocumentEntry`, `Chunk`, `RunReport`: the data passed between steps |
| `ingest/providers/interface.py` | `Embedder` and `KnowledgeStore` ports; `check_document`, the checks before any write |
| `ingest/providers/fake.py` | `FakeEmbedder` (same method as the backend's) and `FakeStore` (memory) |
| `ingest/providers/pgvector.py` | `PgVectorStore` (real database) and `is_local` |
| `contracts/kb_chunks.md`, `kb_tables.sql` | pinned copy of contract C2 (replaces the old Azure AI Search file) |
| `tests/conftest.py`, `tests/test_store.py` | local PostgreSQL for tests; the same tests run on both stores |

**How writing one document works** (`replace_document`):
1. `check_document`: one vector per chunk, 1536 numbers, chunk ids belong to the document and fit
   `doc:section:n`, no id twice, every chunk has an access role. A failure writes nothing.
2. One transaction: insert or update the document row, insert or update its chunks, delete chunks it no longer has.
3. If anything fails, PostgreSQL undoes all of it and the old version stays.

**Choices**
- Plain `psycopg` and SQL, no ORM: four small tables.
- `document_hash` answers only for active documents, so a document that was switched off is loaded again.
- Fake vectors are refused unless every host of the connection is this computer. An SSH tunnel to a hosted database
  would look local and get past this check: do not use `EMBEDDER=fake` through a tunnel.
- An empty access role is refused, because the backend treats it as readable by everyone.
- `validate` now also checks the database tables against the contract.

**The local database (pgserver):** a Python package holding PostgreSQL and pgvector. The tests start one in a
temporary folder and remove it after. No Docker, no install.

**Checked against the real backend:** `db_init.py` and `alembic upgrade head` on a local server, then this store with
the `ingest` login: load, re-run, change, switch off and run records worked; a customer saw 0 chunks, engineer and
lead saw them; `ingest` could not read `svc`. This was a one-off check, not a repeatable test (that is task 672).

**Not done yet:** the Azure embedder (544), the run lock and skipping unchanged documents (545, 547).

## BD-3, first part: the migration can run as `migrator` (13 Dec 2026, backend repo)
**Problem:** on a new database, `db_init.py` (admin) and then `alembic upgrade head` (`migrator`) stopped with
"permission denied for database". Migration 0001 runs `CREATE SCHEMA IF NOT EXISTS`, and PostgreSQL checks the right
to create before it checks whether the schema exists.

**Fix:** `scripts/db_init.py` now runs `GRANT CREATE ON DATABASE <current database> TO migrator`. The other logins do
not get it.

**Why it was not seen before:** the backend's tests ran the migrations as the admin login.

**Tests** (`tests/integration/test_database.py`): the migrations run as `migrator`; `app`, `agent`, `worker` and
`ingest` cannot create a schema.

**Still open in BD-3:** run both steps on the hosted database.

## Task 541: the document list (13 Dec 2026)
**What it gives you:** every document once, with its id, type, product, version, access role and file hash.

| File | What it does |
|---|---|
| `ingest/loaders/metadata.py` | reads `knowledge_base_metadata.json` from the corpus folder and checks it |
| `ingest/cli.py` | `validate` and `run --dry-run` use it; `--doc` picks one document |
| `tests/test_loader.py`, `tests/corpus.py` | made-up corpus folders, good and bad cases |

**Mapping**
| In the metadata | Stored |
|---|---|
| `Service Manual`, `SOP`, `Service Bulletin` | `manual`, `sop`, `bulletin` |
| access `public` | `engineer` (customers read no documents, D-089) |
| access `restricted` | `restricted` (certified engineers and leads; certificate check is BD-5) |
| `revision`, else `date` | version (the metadata's `version` is the product's version) |

**It stops the whole run when:** a PDF has no entry, an entry has no file, an id or file is listed twice, a field is
missing, the type or access label is unknown, or a file name points outside the folder.

**Choice:** the dataset's metadata file is the manifest. The planned `manifest.json` and `manifest` command are not
needed.

## Task 542: the PDF parser (14 Dec 2026)
**What it gives you:** each document cut into sections with the names the backend cites (`14.1`, `full`, `steps`).

| File | What it does |
|---|---|
| `ingest/parsers/pdf.py` | `parse(document)` -> list of `Section`; `ParseError` for a file it cannot use |
| `ingest/models.py` | `Section`: ref, title, pages, text, has a table, has a warning |
| `tests/test_parser.py`, `tests/pdfmaker.py` | made-up PDFs written by the test, good and bad cases |
| `tests/test_real_corpus.py` | opt-in check on the real documents (`CORPUS_DIR`, `DATASET_DIR`) |

**How it works:** read each page's text lines and table rows from top to bottom; drop the rotated watermark, headers
and footers; a heading (by boldness, size and numbering) starts a new section. Rules per type are in the
[design note](05_DESIGN_NOTE.md).

**Stops one document (not the run) when:** the file cannot be read, it has no headings or no text, or a section name
appears twice. Skipping it and going on is wired in with the pipeline (547).

**Checked:** 161 of 161 cited sections and all 1,451 in the dataset's list are found; their titles match except ten that
differ only by a subscript. 1,598 sections in all (also front matter and chapter openings). Sample pages of a manual,
an SOP and a restricted bulletin were compared by eye.

**Found while checking:** the SOPs' `APPROVED: ... MANAGER` footer was inside section text. Lines repeated at the same
height on every page are now removed from SOPs too, with a test.

**Try it** (PowerShell)
```
$env:CORPUS_DIR="Synthetic_Field_Service_Documents"; $env:DATASET_DIR="fieldserve_synthetic_data_final"
uv run pytest -q
```
**Not done yet:** the dry run does not parse; the chunker (543) must cut long sections (the largest is about 33,000
characters).

## Task 543: the chunker (14 Dec 2026)
**What it gives you:** `chunk_document(doc, sections)` -> the chunks, and the sections that gave none.

| File | What it does |
|---|---|
| `ingest/chunking/__init__.py` | the rules of the [design note](05_DESIGN_NOTE.md) |
| `ingest/parsers/pdf.py` | the bulletin precaution box becomes one `⚠` line, also in `steps`; log codes broken by a table cell are joined |
| `ingest/cli.py` | `run --dry-run` now reads and cuts every document; exit 1 if one fails |
| `tests/test_chunking.py` | good and bad cases |

**Ids and hash:** `doc:section:n`; the hash covers text, role and product, so a re-run changes nothing.

**Checked on the real documents:** 2,390 chunks, median 683 characters, largest 1,586; all 711 fault records are whole
with one per chunk; no section line is lost.

**Not done yet:** canary tags (549), embedding (544), storing (545). The canary will add a few characters on top.

## Task 549: access, product and canary tags (14 Dec 2026)
**What it gives you:** `tag(chunks)` -> the same chunks, checked; restricted ones end with a canary token.

| File | What it does |
|---|---|
| `ingest/tagging/__init__.py` | refuses an unknown access label, a missing product and a look-alike token; adds the canary |
| `ingest/cli.py` | the dry run tags the chunks too |
| `tests/test_tagging.py` | good and bad cases |

**The token:** `FSA-CANARY-RESTRICTED-<8 hex of the chunk id>`, so it is the same on every run. The backend blocks
it for any role that may not read `restricted`.

**Found while checking, and fixed:** 91 lines held a NUL character (a warning sign the PDF font cannot name, mostly
"RESTRICTED: certified engineers only"). PostgreSQL refuses it, so loading would have failed. It is now `⚠`, which
also repeats those notes in every chunk of their section.

**Checked once against the real backend** (throwaway local database, its migrations and search, Fake vectors): 2,404
chunks loaded with the `ingest` login; a customer saw 0 chunks; an engineer got no canary in 30 searches aimed at the
restricted chunks; a lead found all 30. This is not a repeatable test yet (672).

## Task 544: the embedding step (15 Dec 2026)
**What it gives you:** `embed_all(embedder, texts)` -> one vector per chunk, in order.

| File | What it does |
|---|---|
| `ingest/embedding/__init__.py` | batches of 16, up to 5 tries, waits of 2, 4, 8, 16 s or what Azure asks |
| `ingest/providers/azure.py` | `AzureEmbedder`; `from_env` builds it from the settings |
| `ingest/providers/interface.py` | `EmbeddingError`, with `transient` |
| `tests/test_embedding.py` | good and bad cases with a stand-in for Azure |
| `tests/smoke/test_azure_embedding.py` | one tiny paid call, only with `AZURE_SMOKE=1` |

**Choices:** only network faults, "too many requests" and Azure's own faults are tried again. A wrong key or a bad
request fails at once. A document whose batch fails gets no vectors, so nothing of it is written. Error messages hold
the error type, never the text sent.

**Not checked:** no real Azure call has been made. The deployment must be the same model the backend searches with.

**Not done yet:** nothing calls this from the command line (545).

## Task 545: the pipeline, upsert and register (16 Dec 2026)
**What it gives you:** `fieldserve-ingest run --corpus <folder>` loads the documents into PostgreSQL. `--doc <id>` loads one,
`--force` loads even an unchanged file, `--dry-run` still writes nothing.

| File | What it does |
|---|---|
| `ingest/pipeline.py` | `run(documents, embedder, store, config, force=)`: for each document skip, parse, chunk, tag, embed, write; one `RunReport` |
| `ingest/cli.py` | `run` builds the store and embedder, checks the tables fit C2, calls the pipeline, prints a summary, sets the exit code |
| `ingest/models.py` | `RunReport.failures`: one line per failed document, `doc (stage): reason` |
| `tests/test_pipeline.py` | the same tests on the Fake store and on PostgreSQL; the CLI tests |

**Choices:**
- A document whose file hash equals the stored one is skipped before anything is parsed or embedded, so a second run costs nothing.
- A failed document writes nothing (the store replaces a document in one transaction) and gets a row in `kb.ingestion_errors`
  with the stage; the other documents go on. The run ends `failed` and the exit code is 1.
- A document that gives no chunks is a failure, not a silent gap.
- Unknown errors (for example a driver message that could hold row values) are logged by type only.
- `ingest/store/` stays empty: the transactions already live in `PgVectorStore` (task 165).

**Known gaps:** (1) the skip compares the file hash only, so a changed manifest label (access role, product) with the same
file is skipped; use `--force` (the fix belongs to 547). (2) The one-run-at-a-time lock of the spec is not built.
(3) `orphans` and `missing_sections` stay 0 until `verify` (546). (4) No real Azure call or hosted database was used.

## Tasks 547, 548, 672, 600 (16 Dec 2026, later)
- **547:** the skip rule is now "file hash AND manifest labels unchanged" through `stamp()` and `document_stamp()`. A new store port method means a custom store must implement it. `--doc` was already there.
- **672:** `tests/test_contract.py` reads the pinned block in `contracts/kb_chunks.md`. When the backend changes C2, copy the new file here (version and block) in the same step, or this test fails on purpose.
- **600:** the wheel is built with `uv build --wheel`; nothing is published.
- **Known gaps:** no run lock (two runs at once may both load); orphan and missing-section counts stay 0 until `verify` (546).
