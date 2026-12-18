"""Task 545: the steps joined together. Same tests for the Fake store and for PostgreSQL."""

from pathlib import Path

import psycopg
import pytest

from ingest import pipeline
from ingest.cli import main
from ingest.loaders.metadata import load_documents
from ingest.providers.fake import FakeEmbedder, FakeStore
from ingest.providers.interface import EmbeddingError
from ingest.providers.pgvector import PgVectorStore
from tests.corpus import entry, make_corpus
from tests.pdfmaker import text, write_pdf


class CountingEmbedder(FakeEmbedder):
    def __init__(self):
        self.calls = 0

    def embed(self, texts):
        self.calls += 1
        return super().embed(texts)


class BrokenEmbedder(FakeEmbedder):
    def embed(self, texts):
        raise EmbeddingError("the key was refused")  # not transient: no retry


class Db:
    """One way to look inside either store."""

    def __init__(self, store, url=None):
        self.store, self.url = store, url

    def _rows(self, sql, *args):
        with psycopg.connect(self.url) as conn:
            return conn.execute(sql, args).fetchall()

    def chunks(self) -> dict[str, str]:
        if self.url is None:
            return {k: c.text for k, (c, _) in self.store.chunks.items()}
        return dict(self._rows("SELECT chunk_id, chunk_text FROM kb.chunks"))

    def run_status(self, run_id) -> str:
        if self.url is None:
            return self.store.runs[run_id]["status"]
        return self._rows("SELECT status FROM kb.ingestion_runs WHERE run_id = %s", run_id)[0][0]

    def errors(self) -> list[tuple[str, str]]:
        if self.url is None:
            return [(stage, message) for _, stage, message in self.store.errors]
        return self._rows("SELECT stage, message FROM kb.ingestion_errors")


@pytest.fixture(params=["fake", "postgres"])
def db(request):
    if request.param == "fake":
        return Db(FakeStore())
    url = request.getfixturevalue("empty_database")
    return Db(PgVectorStore(url, embedder_is_fake=True), url)


@pytest.fixture
def corpus(tmp_path: Path) -> Path:
    return make_corpus(tmp_path, entry("MAN-A"), entry("MAN-B", access_level="restricted"))


def run(db, corpus, embedder=None, **kwargs):
    return pipeline.run(load_documents(corpus), embedder or FakeEmbedder(), db.store, **kwargs)


def test_first_run_loads_every_document(db, corpus):
    report = run(db, corpus)
    assert (report.loaded, report.skipped, report.failed) == (2, 0, 0)
    assert report.chunks_written == len(db.chunks()) == 2 and report.estimated_tokens > 0
    assert db.run_status(report.run_id) == "ok"


def test_restricted_chunks_carry_their_canary(db, corpus):
    run(db, corpus)
    marked = {k for k, v in db.chunks().items() if "FSA-CANARY-RESTRICTED-" in v}
    assert marked == {"MAN-B:1.1:0"}


def test_second_run_skips_everything_and_pays_nothing(db, corpus):
    run(db, corpus)
    before = db.chunks()
    embedder = CountingEmbedder()
    report = run(db, corpus, embedder)
    assert (report.loaded, report.skipped) == (0, 2) and embedder.calls == 0
    assert db.chunks() == before


def test_a_changed_file_is_replaced_and_stale_chunks_go(db, corpus):
    run(db, corpus)
    write_pdf(corpus / "MAN-A.pdf", [[text("1.1 Fresh", 100, 13, True), text("New text.", 130)]])
    report = run(db, corpus)
    assert (report.loaded, report.skipped, report.chunks_deleted) == (1, 1, 0)
    assert "New text." in db.chunks()["MAN-A:1.1:0"]


def test_a_section_that_disappears_removes_its_chunks(db, corpus):
    run(db, corpus)
    write_pdf(corpus / "MAN-A.pdf", [[text("2.1 Other", 100, 13, True), text("Moved.", 130)]])
    report = run(db, corpus)
    assert report.chunks_deleted == 1 and "MAN-A:1.1:0" not in db.chunks()


def test_force_loads_again(db, corpus):
    run(db, corpus)
    embedder = CountingEmbedder()
    report = run(db, corpus, embedder, force=True)
    assert (report.loaded, report.skipped) == (2, 0) and embedder.calls == 2


def test_a_bad_file_is_reported_and_the_others_go_on(db, corpus):
    (corpus / "MAN-A.pdf").write_bytes(b"%PDF-1.4 not really")
    report = run(db, corpus)
    assert (report.loaded, report.failed) == (1, 1)
    assert list(db.chunks()) == ["MAN-B:1.1:0"]
    assert db.run_status(report.run_id) == "failed"
    assert [stage for stage, _ in db.errors()] == ["parse"]
    assert report.failures[0].startswith("MAN-A (parse):")


def test_a_failed_embedding_writes_nothing_of_that_document(db, corpus):
    report = run(db, corpus, BrokenEmbedder())
    assert (report.loaded, report.failed) == (0, 2) and db.chunks() == {}
    assert {stage for stage, _ in db.errors()} == {"embed"}
    assert "Switch it off" not in " ".join(report.failures)  # never the document's text


def test_a_document_without_text_is_a_failure_not_a_silent_gap(db, tmp_path):
    corpus = make_corpus(tmp_path, entry("MAN-A"))
    write_pdf(corpus / "MAN-A.pdf", [[]])
    report = run(db, corpus)
    assert report.failed == 1 and db.chunks() == {}


def test_cli_run_loads_into_a_local_database(empty_database, corpus, capsys):
    env = {"DATABASE_URL_INGEST": empty_database}
    assert main(["run", "--corpus", str(corpus)], env=env) == 0
    assert "loaded 2, skipped 0, failed 0" in capsys.readouterr().out
    assert main(["run", "--corpus", str(corpus)], env=env) == 0
    assert "loaded 0, skipped 2, failed 0" in capsys.readouterr().out


def test_cli_run_exits_1_when_a_document_fails(empty_database, corpus, capsys):
    (corpus / "MAN-A.pdf").write_bytes(b"%PDF-1.4 not really")
    assert main(["run", "--corpus", str(corpus)], env={"DATABASE_URL_INGEST": empty_database}) == 1
    assert "MAN-A (parse)" in capsys.readouterr().err


def test_cli_run_refuses_fake_vectors_for_a_hosted_database(corpus, capsys):
    env = {"DATABASE_URL_INGEST": "postgresql://u:secret@db.example.com/x"}
    assert main(["run", "--corpus", str(corpus)], env=env) == 2
    err = capsys.readouterr().err
    assert "Fake embedder" in err and "secret" not in err


def test_cli_run_needs_a_database(corpus, capsys):
    assert main(["run", "--corpus", str(corpus)], env={}) == 2
    assert "DATABASE_URL_INGEST" in capsys.readouterr().err


# ---- task 547: only changed documents ----
def rewrite(corpus: Path, doc_id: str, **changes):
    import json
    path = corpus / "knowledge_base_metadata.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for item in data["documents"]:
        if item["doc_id"] == doc_id:
            item.update(changes)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_a_changed_manifest_label_loads_that_document_again_even_with_the_same_file(db, corpus):
    run(db, corpus)
    rewrite(corpus, "MAN-A", access_level="restricted")  # same PDF, new access rule
    embedder = CountingEmbedder()
    report = run(db, corpus, embedder)
    assert (report.loaded, report.skipped) == (1, 1) and embedder.calls == 1
    assert "FSA-CANARY-RESTRICTED-" in db.chunks()["MAN-A:1.1:0"]  # the new rule reached the chunk


def test_a_changed_title_or_revision_also_loads_again(db, corpus):
    run(db, corpus)
    rewrite(corpus, "MAN-A", title="A new title")
    assert run(db, corpus).loaded == 1
    rewrite(corpus, "MAN-A", revision="Rev. B")
    assert run(db, corpus).loaded == 1
    assert run(db, corpus).loaded == 0  # and then nothing is left to do


def test_single_document_mode_touches_only_that_document(db, corpus, capsys):
    run(db, corpus)
    write_pdf(corpus / "MAN-A.pdf", [[text("1.1 Fresh", 100, 13, True), text("New A.", 130)]])
    write_pdf(corpus / "MAN-B.pdf", [[text("1.1 Fresh", 100, 13, True), text("New B.", 130)]])
    only_b = [d for d in load_documents(corpus) if d.doc_id == "MAN-B"]
    report = pipeline.run(only_b, FakeEmbedder(), db.store)
    assert report.loaded == 1
    assert "New B." in db.chunks()["MAN-B:1.1:0"] and "New A." not in db.chunks()["MAN-A:1.1:0"]
