# Technical specification

## 1. Layout
| Path | Holds |
|---|---|
| `ingest/cli.py` | argument parsing, exit codes |
| `ingest/config.py` | settings from the environment; chunk size, overlap, batch size |
| `ingest/pipeline.py` | the steps in order; skip, replace, report |
| `ingest/loaders/` | manifest and file reading |
| `ingest/parsers/` | `pdf.py` (pdfplumber), and `markdown.py` if the dataset needs it |
| `ingest/chunking/` | sections to chunks |
| `ingest/tagging/` | access, product, canary |
| `ingest/embedding/` | batching and retry |
| `ingest/providers/` | `interface.py`, `fake.py`, `azure.py`, `pgvector.py` |
| `ingest/store/` | transactions, documents, runs, errors |
| `ingest/reports/` | counts, orphans, section check, spot searches |
| `contracts/` | pinned copy of contract C2 and of the `kb` table SQL from the backend |

## 2. Data types
| Type | Fields |
|---|---|
| `DocumentEntry` | doc_id, path, doc_type, title, product_id, acl_role, version, sha256 |
| `Section` | section_ref, title, page_from, page_to, text, has_table, has_warning |
| `Chunk` | chunk_id, doc_id, section_ref, text, acl_role, product_id, content_hash |
| `RunReport` | run_id, loaded, skipped, failed, chunks_written, chunks_deleted, orphans, missing_sections, estimated_tokens |

## 3. Interfaces
```python
class Embedder(Protocol):
    dimensions: int                                  # 1536
    is_fake: bool
    def embed(self, texts: list[str]) -> list[list[float]]: ...

class KnowledgeStore(Protocol):
    def document_hash(self, doc_id: str) -> str | None: ...
    def replace_document(self, doc: DocumentEntry, chunks: list[Chunk], vectors: list[list[float]]) -> int: ...  # one transaction; old chunks removed
    def deactivate(self, doc_id: str) -> None: ...
    def start_run(self) -> str: ...
    def finish_run(self, report: RunReport) -> None: ...
    def log_error(self, run_id: str, stage: str, message: str) -> None: ...
```

## 4. Manifest
The dataset's `knowledge_base_metadata.json`, in the corpus folder, is the manifest. Fields used: `doc_id`,
`filename`, `document_type`, `title`, `product_id`, `access_level`, `revision` (else `date`). Access `public` becomes
`engineer`; `restricted` stays `restricted`. A PDF without an entry, or the reverse, stops the run.

## 5. Rules of the parts
| Part | Rule |
|---|---|
| section_ref | the number printed in the heading, for example `14.1`; text before the first heading is `0`; a service bulletin is one section, `full` (the catalogue cites it so) |
| chunk size | about 400 tokens, counted as 4 characters per token; overlap 15 % |
| chunk_id | `doc:section:n`; only letters, digits, `_ . -` in the parts |
| content_hash | chunk: sha256 of text and tags; document: sha256 of the file |
| canary | restricted chunks end with `FSA-CANARY-<ROLE>-<8 hex>`, the same for the same chunk every time |
| retry | 3 tries, waiting 2, 4, 8 seconds, for rate limits and network errors |
| lock | one advisory lock per database, so two runs cannot overlap |

## 6. Commands
| Command | Does | Writes | Costs |
|---|---|---|---|
| `validate` | settings, manifest, connection, table shape, vector size | no | no |
| `run --dry-run` | parse and chunk, show numbers and token estimate | no | no |
| `run` | load changed documents | yes | embeddings |
| `run --doc <id>` | one document | yes | embeddings |
| `run --force` | load even if unchanged | yes | embeddings |
| `run --deactivate-missing` | switch off documents no longer in the folder | yes | no |
| `verify` | orphans, cited sections, spot searches | no | a few embeddings |

Exit codes: `0` all good, `1` some documents failed, `2` wrong settings or manifest (nothing written).

## 7. Report (also saved as JSON under `reports/`, not committed)
`loaded, skipped, failed (with stage and reason), chunks written and deleted, orphan chunks, cited sections found out of
161, estimated tokens, time`. Restricted text never appears in a report or a log.
