"""The two ports of the pipeline (Embedder, KnowledgeStore) and the checks every store makes."""

import re
from typing import Protocol

from ingest.models import Chunk, DocumentEntry, RunReport

DIMENSIONS = 1536  # size of kb.chunks.embedding (contract C2)
CHUNK_ID = re.compile(r"^[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+:[0-9]+$")  # contract C2


class EmbeddingError(Exception):
    """The texts could not be embedded. `transient` means trying again may work."""

    def __init__(self, message: str, *, transient: bool = False, retry_after: float | None = None):
        super().__init__(message)
        self.transient = transient
        self.retry_after = retry_after  # seconds the service asked us to wait


class Embedder(Protocol):
    dimensions: int
    is_fake: bool

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class KnowledgeStore(Protocol):
    def document_hash(self, doc_id: str) -> str | None:
        """File hash of an ACTIVE document. None means: load it (new, or switched off before)."""

    def document_stamp(self, doc_id: str) -> tuple | None:
        """What was loaded for an ACTIVE document: the file hash and the manifest labels, in the
        order of `stamp()`. A document is skipped only when this equals `stamp(entry)` (547)."""

    def replace_document(
        self, doc: DocumentEntry, chunks: list[Chunk], vectors: list[list[float]]
    ) -> int:
        """Write a document and its chunks in one step. Returns how many old chunks were removed."""

    def deactivate(self, doc_id: str) -> None: ...

    def is_removed(self, doc_id: str) -> bool:
        """True when a person took the document out of search (status `removed`). A folder run
        leaves it out, so it does not come back at the next start."""

    def set_removed(self, doc_id: str, removed: bool) -> bool:
        """Take a document out of search, or put it back. False when there was nothing to change."""

    def last_embedder(self) -> str | None:
        """The embedder of the newest run that wrote passages; None before the first one."""

    def start_run(self) -> str: ...
    def finish_run(self, report: RunReport) -> None: ...
    def log_error(self, run_id: str, stage: str, message: str) -> None: ...


def stamp(doc: DocumentEntry) -> tuple:
    """File hash plus every manifest label that is written to the database. If any of them
    changes, the document is loaded again (the access role is copied onto every chunk)."""
    return (doc.sha256, doc.doc_type, doc.title, doc.product_id, doc.acl_role, doc.version,
            doc.required_certs)


def check_document(doc: DocumentEntry, chunks: list[Chunk], vectors: list[list[float]]) -> None:
    """Stop bad input before anything is written. Messages never hold document text."""
    if len(chunks) != len(vectors):
        raise ValueError(f"{doc.doc_id}: {len(chunks)} chunks but {len(vectors)} vectors")
    seen = set()
    for chunk, vector in zip(chunks, vectors, strict=True):
        if chunk.doc_id != doc.doc_id or not chunk.chunk_id.startswith(f"{doc.doc_id}:"):
            raise ValueError(f"{doc.doc_id}: chunk {chunk.chunk_id} belongs to another document")
        if not CHUNK_ID.match(chunk.chunk_id):
            raise ValueError(f"{doc.doc_id}: bad chunk id {chunk.chunk_id}")
        if chunk.chunk_id in seen:
            raise ValueError(f"{doc.doc_id}: chunk id used twice: {chunk.chunk_id}")
        seen.add(chunk.chunk_id)
        if not chunk.acl_role:  # an empty role would be readable by everyone
            raise ValueError(f"{doc.doc_id}: chunk {chunk.chunk_id} has no access role")
        if len(vector) != DIMENSIONS:
            raise ValueError(f"{doc.doc_id}: a vector has {len(vector)} numbers, not {DIMENSIONS}")
    if not doc.acl_role:
        raise ValueError(f"{doc.doc_id}: the document has no access role")
