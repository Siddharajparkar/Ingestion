# Local hardening checklist
Tick every box on the local database before loading the hosted one.

## Correctness
- [ ] Every corpus file is in the manifest exactly once
- [ ] All 161 cited (document, section) pairs exist in `kb.chunks`
- [ ] 10 sections compared by hand with the source, including one table and one warning box
- [ ] No chunk crosses a section; no empty chunk
- [ ] Second run: 0 documents written, 0 embedding calls
- [ ] Changed file: only that document re-indexed, stale chunks gone

## Failure
- [ ] A damaged file is logged and the others still load
- [ ] Embedding service down or rate limited: retries, then that document is rolled back
- [ ] Database connection lost mid-run: no half document; the next run finishes the job
- [ ] Two runs at once: the second waits or stops (advisory lock)
- [ ] `--dry-run` writes nothing and calls no paid service

## Safety
- [ ] No secret in the repo, logs or reports (search for them)
- [ ] Restricted text never appears in logs or reports
- [ ] Unknown access label stops the document
- [ ] Customer-role search returns no restricted chunk and no canary
- [ ] Fake embedder refused for a non-local database
- [ ] All SQL uses parameters; file names cannot escape the corpus folder
- [ ] The program uses the `ingest` login, not the admin login
