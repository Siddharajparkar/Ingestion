"""A throwaway PostgreSQL with pgvector (pgserver, no Docker) holding the pinned kb tables."""

from pathlib import Path

import psycopg
import pytest

SQL = Path(__file__).resolve().parents[1] / "contracts" / "kb_tables.sql"


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    pgserver = pytest.importorskip("pgserver", reason="pgserver needs Python below 3.13")
    server = pgserver.get_server(tmp_path_factory.mktemp("pg"), cleanup_mode="stop")
    url = server.get_uri()
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(SQL.read_text(encoding="utf-8"))
    yield url
    server.cleanup()


@pytest.fixture
def empty_database(database_url):
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("TRUNCATE kb.chunks, kb.documents, kb.ingestion_errors, kb.ingestion_runs")
    return database_url
