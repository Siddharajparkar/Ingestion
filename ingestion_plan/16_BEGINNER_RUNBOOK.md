# 16_BEGINNER_RUNBOOK: load the knowledge, step by step

For a beginner. You run this from your own laptop (decision D-087). Nothing here needs Docker. Never put a key or password in a file in the repo.

## What this does
It reads the manuals, SOPs and bulletins from a folder, cuts them into sections ("chunks"), labels each chunk with who may read it, turns each chunk into numbers ("embedding") and writes everything to the database. Run it again and only changed documents are loaded.

## A. Install and test (no Azure)
1. Install Git, `uv` and Python 3.12 (3.11 also works; the local test database needs Python below 3.13).
2. Put this repo on a safe branch the same way as `docs/BEGINNER_GUIDE.md` Part 1 in the backend repo (copy over, check `git diff`, commit locally, do not push).
3. In the repo folder: `uv sync --frozen`, then `uv run pytest -q`.
   Expect: about 137 passed and 5 skipped (the 5 need paid calls or the real corpus).
4. Copy `.env.example` to `.env` (never commit it).

## B. Look before you load (writes nothing)
1. Put the corpus (the PDFs and `knowledge_base_metadata.json`) in a folder **outside** this repo, for example `C:\work\corpus`.
2. `uv run fieldserve-ingest run --dry-run --corpus C:\work\corpus`
   Expect: the list of documents with their ids and access roles. Restricted stays restricted; public becomes `engineer`.
3. Fix any complaint about the manifest before going on.

## C. Practise on a local database with fake vectors
1. Start any local PostgreSQL 16 with pgvector and create the tables from `contracts/kb_tables.sql` (or run the backend's migrations).
2. Set `DATABASE_URL_INGEST` to that local database's ingest login. Leave `EMBEDDER=fake`.
3. `uv run fieldserve-ingest validate`, then `uv run fieldserve-ingest run --corpus C:\work\corpus`.
   Expect: "loaded N, skipped 0, failed 0". Run it again: "loaded 0, skipped N".
4. Fake vectors are refused on a hosted database. This is a safety rule.

## D. Load for real (after the backend guide's Azure steps 1 and 2 pass)
1. In `.env`: `EMBEDDER=azure`, the endpoint, key, API version, `AZURE_OPENAI_EMBED_DEPLOYMENT`, `AZURE_OPENAI_EMBED_DIMENSIONS=1536`, and `DATABASE_URL_INGEST` for the **hosted** database's ingest login. The deployment must be the same one the backend uses.
2. `uv run fieldserve-ingest validate` (checks settings and tables, writes nothing).
3. Test one document first: `uv run fieldserve-ingest run --corpus C:\work\corpus --doc <doc_id>`
4. Then everything: `uv run fieldserve-ingest run --corpus C:\work\corpus`
   Expect: the summary line with loaded, skipped, failed, chunks written and an estimated token count. A failed document prints its stage (parse, chunk, tag, embed, write) and never its text. The command exits with 1 if any document failed.
5. Check in the database: `kb.documents` has one row per document with `status = active`; `kb.chunks` has rows; `kb.ingestion_runs` has your run.

## E. Check the search (needs the backend running against the same database)
Log in as an engineer and call `GET /api/v1/kb/sections/{chunk_id}` for a chunk id from step D. Then ask five sample questions through the Copilot once it is built (task 601). A restricted chunk must **not** be readable by a customer.

## When it goes wrong
| Message | Meaning and fix |
|---|---|
| "needs DATABASE_URL_INGEST" | set it in `.env` |
| "fake vectors on a hosted database" | set `EMBEDDER=azure` |
| parse failed | the PDF is damaged or is a scan with no text; get a text version |
| embed failed, 401 or 404 | wrong key, endpoint or deployment name |
| loaded 0, skipped N when you changed a file | the file hash is the same; use `--force` |
| search finds nothing | backend and ingestion use different embedding deployments |

## Not built yet
Task 546 (the full bulk load report) and 601 (sample questions) need the hosted database (task 101).
