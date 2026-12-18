"""PostgreSQL + pgvector store (contract C2). Uses the `ingest` login, which may write kb.* only."""

import os
import uuid
from dataclasses import asdict

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb

from ingest.models import Chunk, DocumentEntry, RunReport
from ingest.providers.interface import DIMENSIONS, check_document

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def is_local(url: str) -> bool:
    """True only when every host the connection could go to is this computer."""
    info = conninfo_to_dict(url)
    if info.get("service") or os.environ.get("PGSERVICE"):
        return False  # a service file can point anywhere
    hosts = []
    for key, variable in (("host", "PGHOST"), ("hostaddr", "PGHOSTADDR")):
        value = info.get(key) or os.environ.get(variable)
        if value:
            hosts += str(value).split(",")
    return all(h in LOCAL_HOSTS or h.startswith("/") for h in hosts)  # "/..." is a local socket


def _vector(values: list[float]) -> str:
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


class PgVectorStore:
    def __init__(self, url: str, *, embedder_is_fake: bool):
        # Fake vectors would silently break search, so they may only go to this computer.
        if embedder_is_fake and not is_local(url):
            raise ValueError("the Fake embedder may only write to a database on this computer")
        self._url = url

    def _connect(self) -> psycopg.Connection:
        # `with` makes one transaction: commit at the end, roll back on any error
        return psycopg.connect(self._url, connect_timeout=10)

    def document_hash(self, doc_id: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT content_hash FROM kb.documents WHERE doc_id = %s AND status = 'active'",
                (doc_id,),
            ).fetchone()
        return row[0] if row else None

    def document_stamp(self, doc_id: str) -> tuple | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT content_hash, doc_type, title, product_id, acl_role, version, "
                "coalesce(required_certs, '') "
                "FROM kb.documents WHERE doc_id = %s AND status = 'active'",
                (doc_id,),
            ).fetchone()
        return tuple(row) if row else None

    def replace_document(
        self, doc: DocumentEntry, chunks: list[Chunk], vectors: list[list[float]]
    ) -> int:
        check_document(doc, chunks, vectors)
        rows = [
            (c.chunk_id, c.doc_id, c.section_ref, c.text, _vector(v), c.content_hash,
             c.acl_role, c.product_id)
            for c, v in zip(chunks, vectors, strict=True)
        ]
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO kb.documents (doc_id, doc_type, title, product_id, version, "
                "content_hash, acl_role, required_certs, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, NULLIF(%s, ''), 'active') "
                "ON CONFLICT (doc_id) DO UPDATE SET doc_type = EXCLUDED.doc_type, "
                "title = EXCLUDED.title, product_id = EXCLUDED.product_id, "
                "version = EXCLUDED.version, content_hash = EXCLUDED.content_hash, "
                "acl_role = EXCLUDED.acl_role, required_certs = EXCLUDED.required_certs, "
                "status = 'active'",
                (doc.doc_id, doc.doc_type, doc.title, doc.product_id, doc.version, doc.sha256,
                 doc.acl_role, doc.required_certs),
            )
            cur.executemany(
                "INSERT INTO kb.chunks (chunk_id, doc_id, section_ref, chunk_text, embedding, "
                "content_hash, acl_role, product_id, index_status) VALUES "
                "(%s, %s, %s, %s, %s::public.vector, %s, %s, %s, 'indexed') "
                "ON CONFLICT (chunk_id) DO UPDATE SET section_ref = EXCLUDED.section_ref, "
                "chunk_text = EXCLUDED.chunk_text, embedding = EXCLUDED.embedding, "
                "content_hash = EXCLUDED.content_hash, acl_role = EXCLUDED.acl_role, "
                "product_id = EXCLUDED.product_id, index_status = EXCLUDED.index_status",
                rows,
            )
            cur.execute(
                "DELETE FROM kb.chunks WHERE doc_id = %s AND NOT chunk_id = ANY(%s)",
                (doc.doc_id, [c.chunk_id for c in chunks]),
            )
            return cur.rowcount

    def deactivate(self, doc_id: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE kb.documents SET status = 'inactive' WHERE doc_id = %s", (doc_id,))

    def is_removed(self, doc_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT status FROM kb.documents WHERE doc_id = %s", (doc_id,)
            ).fetchone()
        return bool(row) and row[0] == "removed"

    def set_removed(self, doc_id: str, removed: bool) -> bool:
        old, new = ("active", "removed") if removed else ("removed", "active")
        with self._connect() as conn:
            done = conn.execute(
                "UPDATE kb.documents SET status = %s WHERE doc_id = %s AND status = %s",
                (new, doc_id, old),
            )
            return done.rowcount == 1

    def last_embedder(self) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT counts->>'embedder' FROM kb.ingestion_runs "
                "WHERE coalesce(counts->>'embedder', '') <> '' "
                "AND coalesce((counts->>'chunks_written')::int, 0) > 0 "
                "ORDER BY started_at DESC LIMIT 1"
            ).fetchone()
        return row[0] if row else None

    def problems(self) -> tuple[list[str], int, int]:
        """What `verify` checks in the database. Returns (problems, active documents, passages)."""
        checks = [
            ("active documents without passages",
             "SELECT d.doc_id FROM kb.documents d WHERE d.status = 'active' AND NOT EXISTS "
             "(SELECT 1 FROM kb.chunks c WHERE c.doc_id = d.doc_id)"),
            ("passages without a vector",
             "SELECT chunk_id FROM kb.chunks WHERE embedding IS NULL"),
            (f"passages whose vector is not {DIMENSIONS} long",
             f"SELECT chunk_id FROM kb.chunks WHERE vector_dims(embedding) <> {DIMENSIONS}"),
            ("restricted passages without the leak-check token",
             "SELECT chunk_id FROM kb.chunks WHERE acl_role = 'restricted' "
             "AND position('FSA-CANARY-' in coalesce(chunk_text, '')) = 0"),
            ("passages missing from the keyword index",
             "SELECT chunk_id FROM kb.chunks WHERE coalesce(chunk_text, '') <> '' "
             "AND length(tsv) = 0"),
        ]
        found = []
        with self._connect() as conn:
            for label, sql in checks:
                ids = [r[0] for r in conn.execute(sql).fetchall()]
                if ids:
                    shown = ", ".join(ids[:5]) + (" ..." if len(ids) > 5 else "")
                    found.append(f"{len(ids)} {label}: {shown}")
            documents = conn.execute(
                "SELECT count(*) FROM kb.documents WHERE status = 'active'").fetchone()[0]
            passages = conn.execute("SELECT count(*) FROM kb.chunks").fetchone()[0]
        return found, documents, passages

    def start_run(self) -> str:
        run_id = uuid.uuid4().hex
        with self._connect() as conn:
            conn.execute("INSERT INTO kb.ingestion_runs (run_id) VALUES (%s)", (run_id,))
        return run_id

    def finish_run(self, report: RunReport) -> None:
        with self._connect() as conn:
            # passages left behind by a document that is switched off or gone
            report.orphans = conn.execute(
                "SELECT count(*) FROM kb.chunks c WHERE NOT EXISTS (SELECT 1 FROM kb.documents d "
                "WHERE d.doc_id = c.doc_id AND d.status = 'active')"
            ).fetchone()[0]
            conn.execute(
                "UPDATE kb.ingestion_runs SET finished_at = now(), status = %s, counts = %s, "
                "orphans = %s WHERE run_id = %s",
                ("failed" if report.failed else "ok", Jsonb(asdict(report)), report.orphans,
                 report.run_id),
            )

    def log_error(self, run_id: str, stage: str, message: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO kb.ingestion_errors (error_id, run_id, stage, message) "
                "VALUES (%s, %s, %s, %s)",
                (uuid.uuid4().hex, run_id, stage, message[:500]),
            )

    def check(self) -> list[str]:
        """What is wrong with the tables, for `validate`. An empty list means they fit C2."""
        needed = {
            "documents": {"doc_id", "doc_type", "title", "product_id", "version", "content_hash",
                          "acl_role", "status", "required_certs"},
            "chunks": {"chunk_id", "doc_id", "section_ref", "chunk_text", "embedding", "tsv",
                       "content_hash", "acl_role", "product_id", "index_status"},
            "ingestion_runs": {"run_id", "started_at", "finished_at", "status", "counts",
                               "orphans"},
            "ingestion_errors": {"error_id", "run_id", "stage", "message", "at"},
        }
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod) "
                "FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'kb' AND a.attnum > 0 AND NOT a.attisdropped"
            ).fetchall()
        found = {(table, column): kind for table, column, kind in rows}
        problems = [
            f"kb.{table}.{column} is missing"
            for table, columns in needed.items()
            for column in sorted(columns)
            if (table, column) not in found
        ]
        kind = found.get(("chunks", "embedding"))
        if kind and not kind.endswith(f"vector({DIMENSIONS})"):
            problems.append(f"kb.chunks.embedding is {kind}, expected vector({DIMENSIONS})")
        return problems
