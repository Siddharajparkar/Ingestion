# fieldserve-ingestion

A Python command-line tool that loads field-service documents (PDF) into PostgreSQL with pgvector, where the FieldServe
backend searches them by keywords and by meaning.

```
load -> parse -> chunk -> tag -> embed -> upsert -> register -> report
```

## The easy way: from the backend

Put `CORPUS_DIR=<your document folder>` in the backend's `.env`. `uv run python -m app` then runs this tool at every
start (this repository must sit next to the backend). Unchanged documents are skipped.

## By hand

```powershell
uv sync
copy .env.example .env        # fill in CORPUS_DIR and DATABASE_URL_INGEST
uv run fieldserve-ingest validate
uv run fieldserve-ingest run --dry-run
uv run fieldserve-ingest run
```

`run --doc <id>` loads one document; `--force` reloads unchanged ones. Exit codes: 0 good, 1 some documents failed,
2 wrong settings (nothing written).

## The document folder

It lives outside the repository and holds the PDFs and `knowledge_base_metadata.json`, one entry per file
(`doc_id`, `filename`, `document_type`, `title`, `product_id`, `access_level`, `revision` or `date`).

- `document_type`: Service Manual, SOP or Service Bulletin.
- `product_id` must equal the product model id in the backend, or Triage will not find the document for that machine.
- `access_level`: `public` is readable by engineers and the lead; `restricted` by the lead only, because the
  certificate check for engineers is not built yet.

## Embeddings

`EMBEDDER=fake` (default) works only with a database on this computer. `EMBEDDER=azure` needs the `AZURE_OPENAI_*`
names in `.env` and the **same embedding deployment as the backend**. After switching, run with `--force`.

## Test

```powershell
uv run ruff check .
uv run pytest -q
```

More: [ingestion_plan/](ingestion_plan/README.md). Owner: M1.
