"""In-memory fakes for tests and dry runs. Nothing leaves the process and nothing costs money."""

import hashlib
import math
import uuid
from dataclasses import asdict

from ingest.models import Chunk, DocumentEntry, RunReport
from ingest.providers.interface import DIMENSIONS, check_document, stamp


class FakeEmbedder:
    """Same text, same vector. The same method as the backend's fake, so local search matches."""

    dimensions = DIMENSIONS
    is_fake = True

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(text) for text in texts]

    def _one(self, text: str) -> list[float]:
        raw = b""
        counter = 0
        while len(raw) < self.dimensions:
            raw += hashlib.sha256(f"{counter}:{text}".encode()).digest()
            counter += 1
        vector = [b - 127.5 for b in raw[: self.dimensions]]
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]


class FakeStore:
    def __init__(self):
        self.documents: dict[str, tuple[DocumentEntry, str]] = {}  # doc_id -> (entry, status)
        self.chunks: dict[str, tuple[Chunk, list[float]]] = {}
        self.runs: dict[str, dict] = {}
        self.errors: list[tuple[str, str, str]] = []

    def document_hash(self, doc_id: str) -> str | None:
        doc, status = self.documents.get(doc_id, (None, None))
        return doc.sha256 if status == "active" else None

    def document_stamp(self, doc_id: str) -> tuple | None:
        doc, status = self.documents.get(doc_id, (None, None))
        return stamp(doc) if status == "active" else None

    def replace_document(
        self, doc: DocumentEntry, chunks: list[Chunk], vectors: list[list[float]]
    ) -> int:
        check_document(doc, chunks, vectors)
        new = {c.chunk_id: (c, v) for c, v in zip(chunks, vectors, strict=True)}
        stale = [k for k, (c, _) in self.chunks.items() if c.doc_id == doc.doc_id and k not in new]
        for chunk_id in stale:
            del self.chunks[chunk_id]
        self.chunks.update(new)
        self.documents[doc.doc_id] = (doc, "active")
        return len(stale)

    def deactivate(self, doc_id: str) -> None:
        if doc_id in self.documents:
            self.documents[doc_id] = (self.documents[doc_id][0], "inactive")

    def is_removed(self, doc_id: str) -> bool:
        return self.documents.get(doc_id, (None, None))[1] == "removed"

    def set_removed(self, doc_id: str, removed: bool) -> bool:
        old, new = ("active", "removed") if removed else ("removed", "active")
        if self.documents.get(doc_id, (None, None))[1] != old:
            return False
        self.documents[doc_id] = (self.documents[doc_id][0], new)
        return True

    def last_embedder(self) -> str | None:
        for run in reversed(list(self.runs.values())):
            counts = run.get("counts") or {}
            if counts.get("embedder") and counts.get("chunks_written"):
                return counts["embedder"]
        return None

    def start_run(self) -> str:
        run_id = uuid.uuid4().hex
        self.runs[run_id] = {"status": "running"}
        return run_id

    def finish_run(self, report: RunReport) -> None:
        status = "failed" if report.failed else "ok"
        self.runs[report.run_id] = {"status": status, "counts": asdict(report)}

    def log_error(self, run_id: str, stage: str, message: str) -> None:
        self.errors.append((run_id, stage, message))
