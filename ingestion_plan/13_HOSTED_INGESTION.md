# Loading the hosted database

> The commands work after the pipeline is built. Do `12_HARDENING.md` first.

## Once
1. On the server, allow the extension: Azure Flexible Server, server parameter `azure.extensions` = `VECTOR`.
2. Open the firewall for the laptop's address. Always connect with `sslmode=require`.
3. From the **backend** repo: `python scripts/db_init.py` (admin login, one password per role from the environment),
   then `uv run alembic upgrade head` (migrator login).
4. In this repo's `.env`: `DATABASE_URL_INGEST` for the hosted server and `EMBEDDER=azure`.

## Every load
1. Take a backup of the `kb` schema (`pg_dump -n kb`), or a server snapshot.
2. `uv run fieldserve-ingest validate` (contract, manifest, connection, vector size)
3. `uv run fieldserve-ingest run --dry-run` and read the numbers: documents, chunks, estimated tokens.
4. Try one document: `uv run fieldserve-ingest run --doc <id>`, then search for it through the backend.
5. `uv run fieldserve-ingest run`
6. Check the report: 0 failed, 0 orphans, 161 of 161 sections.
7. Backend step BD-1 (history cases).
8. Ask the 5 sample questions; check the citations. Record the result.

## If something is wrong
- One document: fix it and run `--doc <id>` again.
- Take a document out of search: set its `status` to `inactive` in `kb.documents`.
- Everything: restore the backup.

## Cost
Only embeddings cost money, and only for new or changed text. The dry run shows the token estimate first. For a corpus
of this size it is expected to be small; check the current price of the model before the first full run.
