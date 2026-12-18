> Quickest path: set `CORPUS_DIR` in the backend's `.env` and start the backend. See [../README.md](../README.md).

# Setup (Windows laptop)

1. Install Git and `uv`, and Python 3.11 (`uv` can install it). The local test database needs Python below 3.13.
2. Clone the repo and `cd` into it.
3. Copy `.env.example` to `.env`. Never commit `.env`.
4. `uv sync`
5. `uv run pytest -q` (tests start a throwaway local PostgreSQL with pgvector; no Azure)
6. `uv run fieldserve-ingest run --dry-run --corpus <folder>` (lists the documents; writes nothing)
7. `uv run fieldserve-ingest validate` (settings, and the tables when `DATABASE_URL_INGEST` is set)

Loading: `fieldserve-ingest run --corpus <folder>` writes to `DATABASE_URL_INGEST` (a changed file is replaced, an unchanged one is skipped; `--force` loads anyway). With `EMBEDDER=azure` it costs money.

## Settings (names only)
| Name | Needed for |
|---|---|
| `CORPUS_DIR` | the folder with the documents (outside this repo) |
| `DATABASE_URL_INGEST` | writing `kb.*` with the `ingest` login |
| `EMBEDDER` | `fake` (default) or `azure` |
| `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION` | real embeddings |
| `AZURE_OPENAI_EMBED_DEPLOYMENT`, `AZURE_OPENAI_EMBED_DIMENSIONS` (1536) | must be the **same model the backend uses** |

The names match the backend's, so one set of values works for both.
