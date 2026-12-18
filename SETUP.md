# Ingestion setup

Only needed to load your own PDF documents.

**Easy way:** put `CORPUS_DIR=<document folder>` in the backend's `.env` and start the backend. Keep this folder next
to the backend folder.

**By hand:**
```powershell
uv sync
copy .env.example .env      # set CORPUS_DIR and DATABASE_URL_INGEST
uv run fieldserve-ingest validate
uv run fieldserve-ingest run
```

The document folder holds the PDFs and `knowledge_base_metadata.json`. See [README.md](README.md).
