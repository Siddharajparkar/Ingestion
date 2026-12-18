"""The same tests for the fake and the real store: they must behave alike."""

from dataclasses import replace

import psycopg
import pytest

from ingest.models import Chunk, DocumentEntry, RunReport
from ingest.providers.fake import FakeEmbedder, FakeStore
from ingest.providers.pgvector import PgVectorStore, is_local

DOC = DocumentEntry("man-x", "man-x.pdf", "manual", "Made-up manual", "x100", "engineer", "1", "h1")
EMBEDDER = FakeEmbedder()


def chunks(*texts, doc=DOC):
    return [
        Chunk(f"{doc.doc_id}:1.1:{n}", doc.doc_id, "1.1", t, doc.acl_role, doc.product_id, f"c{n}")
        for n, t in enumerate(texts)
    ]


class Fake:
    def __init__(self):
        self.store = FakeStore()

    def texts(self):
        return {k: c.text for k, (c, _) in self.store.chunks.items()}

    def run_status(self, run_id):
        return self.store.runs[run_id]["status"]


class Postgres:
    def __init__(self, url):
        self.url = url
        self.store = PgVectorStore(url, embedder_is_fake=True)

    def _rows(self, sql, *args):
        with psycopg.connect(self.url) as conn:
            return conn.execute(sql, args).fetchall()

    def texts(self):
        return dict(self._rows("SELECT chunk_id, chunk_text FROM kb.chunks"))

    def run_status(self, run_id):
        return self._rows("SELECT status FROM kb.ingestion_runs WHERE run_id = %s", run_id)[0][0]


@pytest.fixture(params=["fake", "postgres"])
def db(request):
    if request.param == "fake":
        return Fake()
    return Postgres(request.getfixturevalue("empty_database"))


def load(db, doc, parts):
    return db.store.replace_document(doc, parts, EMBEDDER.embed([p.text for p in parts]))


def test_load_then_load_again_changes_nothing(db):
    assert db.store.document_hash("man-x") is None
    assert load(db, DOC, chunks("one", "two")) == 0
    first = db.texts()
    assert load(db, DOC, chunks("one", "two")) == 0
    assert db.texts() == first == {"man-x:1.1:0": "one", "man-x:1.1:1": "two"}
    assert db.store.document_hash("man-x") == "h1"


def test_a_changed_document_drops_stale_chunks(db):
    load(db, DOC, chunks("one", "two"))
    assert load(db, replace(DOC, sha256="h2"), chunks("new")) == 1
    assert db.texts() == {"man-x:1.1:0": "new"}
    assert db.store.document_hash("man-x") == "h2"


def test_other_documents_are_not_touched(db):
    other = replace(DOC, doc_id="man-y")
    load(db, DOC, chunks("one"))
    load(db, other, chunks("other", doc=other))
    load(db, DOC, chunks("changed"))
    assert db.texts()["man-y:1.1:0"] == "other"


@pytest.mark.parametrize(
    "bad",
    [
        chunks("new", doc=replace(DOC, doc_id="man-y")),  # another document's chunk
        chunks("new") * 2,  # same id twice
        [replace(chunks("new")[0], acl_role="")],  # no access role
        [replace(chunks("new")[0], chunk_id="man-x:bad ref:0")],  # not the C2 pattern
    ],
)
def test_bad_chunks_write_nothing(db, bad):
    load(db, DOC, chunks("old"))
    with pytest.raises(ValueError):
        load(db, DOC, bad)
    assert db.texts() == {"man-x:1.1:0": "old"}


def test_wrong_vector_size_writes_nothing(db):
    with pytest.raises(ValueError):
        db.store.replace_document(DOC, chunks("one"), [[0.1, 0.2]])
    assert db.texts() == {}


def test_a_switched_off_document_is_loaded_again(db):
    load(db, DOC, chunks("one"))
    db.store.deactivate("man-x")
    assert db.store.document_hash("man-x") is None
    load(db, DOC, chunks("one"))
    assert db.store.document_hash("man-x") == "h1"


@pytest.mark.parametrize("failed, status", [(0, "ok"), (1, "failed")])
def test_run_and_error_records(db, failed, status):
    run_id = db.store.start_run()
    db.store.log_error(run_id, "parse", "cannot read the file")
    db.store.finish_run(RunReport(run_id, failed=failed))
    assert db.run_status(run_id) == status


def test_database_failure_keeps_the_old_version(empty_database):
    db = Postgres(empty_database)
    load(db, DOC, chunks("old"))
    broken = chunks("new", "bad\x00byte")  # PostgreSQL refuses a NUL byte, after the first writes
    with pytest.raises(psycopg.Error):
        load(db, replace(DOC, sha256="h2"), broken)
    assert db.texts() == {"man-x:1.1:0": "old"} and db.store.document_hash("man-x") == "h1"


def test_vector_and_keyword_search_work(empty_database):
    db = Postgres(empty_database)
    load(db, DOC, chunks("replace the drive belt", "clean the air filter"))
    nearest = psycopg.connect(empty_database).execute(
        "SELECT chunk_id FROM kb.chunks ORDER BY embedding <=> %s::vector LIMIT 1",
        (str(EMBEDDER.embed(["clean the air filter"])[0]),),
    )
    assert nearest.fetchone()[0] == "man-x:1.1:1"
    keyword = db._rows("SELECT chunk_id FROM kb.chunks WHERE tsv @@ to_tsquery('simple', 'belt')")
    assert keyword == [("man-x:1.1:0",)]


def test_check_finds_a_changed_table(empty_database):
    store = PgVectorStore(empty_database, embedder_is_fake=True)
    assert store.check() == []
    with psycopg.connect(empty_database) as conn:
        conn.execute("ALTER TABLE kb.documents RENAME COLUMN title TO name")
    try:
        assert store.check() == ["kb.documents.title is missing"]
    finally:
        with psycopg.connect(empty_database) as conn:
            conn.execute("ALTER TABLE kb.documents RENAME COLUMN name TO title")


@pytest.mark.parametrize(
    "url, local",
    [
        ("postgresql://u@localhost:5432/x", True),
        ("postgresql://u@127.0.0.1/x", True),
        ("postgresql://u@db.example.com/x", False),
        ("postgresql://u@localhost,db.example.com/x", False),
        ("postgresql://u@localhost/x?hostaddr=10.0.0.5", False),
        ("service=prod", False),
    ],
)
def test_fake_vectors_only_go_to_this_computer(url, local, monkeypatch):
    for name in ("PGHOST", "PGHOSTADDR", "PGSERVICE"):
        monkeypatch.delenv(name, raising=False)
    assert is_local(url) is local
    if local:
        PgVectorStore(url, embedder_is_fake=True)
    else:
        with pytest.raises(ValueError, match="Fake"):
            PgVectorStore(url, embedder_is_fake=True)
        PgVectorStore(url, embedder_is_fake=False)  # real vectors may go anywhere
