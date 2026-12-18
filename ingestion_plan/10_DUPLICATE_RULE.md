# Re-runs, changes and duplicates

## Documents
| Situation | Action |
|---|---|
| Same doc_id, same file hash, same tags | skip (nothing written, no embedding cost) |
| Same doc_id, file or tags changed | replace all its chunks in one transaction; remove chunks that no longer exist |
| File removed from the corpus | report it; set `status = 'inactive'` only with `run --deactivate-missing` |
| Two entries with the same doc_id | stop before writing |
| Same content under two doc_ids | report a warning; load both |
| `--force` | embed and write again even if unchanged |

## Cases from work orders (done by the backend, rule D-080)
| Situation | Action |
|---|---|
| Same model, fault, root cause and fix (fingerprint) | one case; the occurrence count goes up |
| Same model and fault, similarity >= 0.92 | linked to the existing case |
| Otherwise | a new case |
| No cause or no fix (maintenance visits) | not a case |

## Chunk ids
`doc:section:n`, with n counted from 0 inside the section. The section number comes from the document itself, so adding a
section elsewhere does not move other ids.
