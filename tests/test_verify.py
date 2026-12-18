"""I-6 and I-7: one embedder for all vectors, and `verify` after a load."""

import psycopg
import pytest

from ingest.cli import main
from tests.test_add import rows, run_add


@pytest.fixture
def note(tmp_path):
    path = tmp_path / "note.md"
    path.write_text("# Cooling\nCheck the fan.\n\n# Filters\nClean the filter.\n", encoding="utf-8")
    return path


def env(url, **more):
    return {"DATABASE_URL_INGEST": url, "EMBEDDER": "fake", **more}


def test_the_run_record_names_the_embedder(empty_database, note):
    run_add(note, empty_database)
    query = "SELECT counts->>'embedder', counts->>'dimensions' FROM kb.ingestion_runs"
    found = rows(empty_database, query)
    assert found == [("fake", "1536")]


def test_a_different_embedder_is_refused_unless_forced(empty_database, note, capsys):
    run_add(note, empty_database)
    with psycopg.connect(empty_database, autocommit=True) as conn:  # as if Azure had loaded them
        conn.execute("UPDATE kb.ingestion_runs SET counts = jsonb_set(counts, '{embedder}', "
                     "'\"azure:embed-3\"')")
    capsys.readouterr()
    assert run_add(note, empty_database, "--force") == 0  # --force: embed again with this model
    assert run_add(note, empty_database, doc_id="NOTE-2") == 0  # the last run is now fake again
    with psycopg.connect(empty_database, autocommit=True) as conn:
        conn.execute("UPDATE kb.ingestion_runs SET counts = jsonb_set(counts, '{embedder}', "
                     "'\"azure:embed-3\"')")
    capsys.readouterr()
    assert run_add(note, empty_database, doc_id="NOTE-3") == 2
    err = capsys.readouterr().err
    assert "embedded with azure:embed-3, this run uses fake" in err and "--force" in err
    query = "SELECT count(*) FROM kb.documents WHERE doc_id = 'NOTE-3'"
    assert rows(empty_database, query) == [(0,)]


def test_verify_passes_after_a_clean_load(empty_database, note, capsys):
    run_add(note, empty_database, access="restricted")
    capsys.readouterr()
    assert main(["verify"], env=env(empty_database)) == 0
    assert "1 active documents, 2 passages, embedder fake; 0 problems" in capsys.readouterr().out


def test_verify_catches_a_broken_document(empty_database, note, capsys):
    run_add(note, empty_database, access="restricted")
    with psycopg.connect(empty_database, autocommit=True) as conn:
        conn.execute("UPDATE kb.chunks SET chunk_text = 'tampered', embedding = NULL "
                     "WHERE chunk_id = 'NOTE-1:1:0'")
        conn.execute("INSERT INTO kb.documents (doc_id, doc_type, status) "
                     "VALUES ('EMPTY', 'sop', 'active')")
    capsys.readouterr()
    assert main(["verify"], env=env(empty_database)) == 1
    err = capsys.readouterr().err
    assert "1 active documents without passages: EMPTY" in err
    assert "1 passages without a vector: NOTE-1:1:0" in err
    assert "1 restricted passages without the leak-check token: NOTE-1:1:0" in err


def test_verify_reports_a_model_mismatch(empty_database, note, capsys):
    run_add(note, empty_database)
    capsys.readouterr()
    azure = {"EMBEDDER": "azure", "AZURE_OPENAI_ENDPOINT": "x", "AZURE_OPENAI_API_KEY": "x",
             "AZURE_OPENAI_API_VERSION": "x", "AZURE_OPENAI_EMBED_DEPLOYMENT": "embed-3",
             "AZURE_OPENAI_EMBED_DIMENSIONS": "1536"}
    assert main(["verify"], env=env(empty_database, **azure)) == 1
    assert "embedded with fake, but EMBEDDER gives azure:embed-3" in capsys.readouterr().err
