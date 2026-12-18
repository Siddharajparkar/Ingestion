# Adding a document type
1. Agree it with the backend: the list is in contract C2 (`contracts/kb_chunks.md`) and in the upload API (`DOC_TYPES`).
2. Add it to the manifest rules in `ingest/loaders` and, if the layout differs, a parser in `ingest/parsers`.
3. Add a small made-up sample file and a test.
4. Decide its default access role. When unsure use `engineer`, never `public`.
5. Log the decision in the backend's `team/DECISIONS.md`.
