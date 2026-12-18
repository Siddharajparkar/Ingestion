"""`fieldserve-ingest add`: one file into the database, the way the backend upload does it."""

from pathlib import Path

import psycopg
import pytest

from ingest.cli import main
from ingest.loaders.metadata import ManifestError, entry_from_file


def run_add(path: Path, url: str, *extra: str, doc_id="NOTE-1", access="engineer") -> int:
    argv = ["add", str(path), "--id", doc_id, "--type", "sop", "--title", "Cooling note",
            "--product", "x100", "--access", access, *extra]
    return main(argv, env={"DATABASE_URL_INGEST": url, "EMBEDDER": "fake"})


def rows(url: str, sql: str, *args):
    with psycopg.connect(url) as conn:
        return conn.execute(sql, args).fetchall()


@pytest.fixture
def note(tmp_path):
    path = tmp_path / "note.md"
    path.write_text("# Cooling\nCheck the fan.\n\n# Filters\nClean the filter.\n", encoding="utf-8")
    return path


def test_add_loads_one_file(empty_database, note, capsys):
    assert run_add(note, empty_database) == 0
    assert "loaded 1" in capsys.readouterr().out
    doc = rows(empty_database, "SELECT doc_type, product_id, acl_role, status FROM kb.documents")
    assert doc == [("sop", "x100", "engineer", "active")]
    ids = [r[0] for r in rows(empty_database, "SELECT chunk_id FROM kb.chunks ORDER BY chunk_id")]
    assert ids == ["NOTE-1:1:0", "NOTE-1:2:0"]


def test_a_second_add_of_the_same_file_does_nothing(empty_database, note, capsys):
    run_add(note, empty_database)
    capsys.readouterr()
    assert run_add(note, empty_database) == 0
    assert "skipped 1" in capsys.readouterr().out


def test_a_changed_file_replaces_the_passages(empty_database, note):
    run_add(note, empty_database)
    note.write_text("# Cooling\nCheck the fan.\n", encoding="utf-8")
    assert run_add(note, empty_database) == 0
    ids = [r[0] for r in rows(empty_database, "SELECT chunk_id FROM kb.chunks")]
    assert ids == ["NOTE-1:1:0"]


def test_access_levels(empty_database, note):
    assert run_add(note, empty_database, access="public") == 0
    assert rows(empty_database, "SELECT acl_role FROM kb.documents") == [("engineer",)]
    assert run_add(note, empty_database, "--force", access="lead") == 0
    assert rows(empty_database, "SELECT acl_role FROM kb.documents") == [("lead",)]
    assert {r[0] for r in rows(empty_database, "SELECT acl_role FROM kb.chunks")} == {"lead"}


def test_restricted_chunks_get_a_canary(empty_database, note):
    assert run_add(note, empty_database, access="restricted") == 0
    texts = [r[0] for r in rows(empty_database, "SELECT chunk_text FROM kb.chunks")]
    assert all("FSA-CANARY-RESTRICTED-" in t for t in texts)


def test_bad_input_is_refused_before_any_write(empty_database, note, capsys):
    argv = ["add", str(note), "--id", "bad id!", "--type", "sop", "--title", "t", "--product", "p"]
    assert main(argv, env={"DATABASE_URL_INGEST": empty_database}) == 2
    assert "the id may hold only" in capsys.readouterr().err
    assert rows(empty_database, "SELECT count(*) FROM kb.documents") == [(0,)]


def test_a_bad_file_fails_with_its_step(empty_database, tmp_path, capsys):
    empty = tmp_path / "empty.txt"
    empty.write_text("   ", encoding="utf-8")
    assert run_add(empty, empty_database) == 1
    assert "(parse)" in capsys.readouterr().err
    assert rows(empty_database, "SELECT count(*) FROM kb.documents") == [(0,)]


def test_dry_run_writes_nothing(empty_database, note, capsys):
    assert run_add(note, empty_database, "--dry-run") == 0
    assert "2 chunks" in capsys.readouterr().out
    assert rows(empty_database, "SELECT count(*) FROM kb.documents") == [(0,)]


def test_entry_needs_a_real_file(tmp_path):
    with pytest.raises(ManifestError, match="not found"):
        entry_from_file(tmp_path / "missing.md", doc_id="D", doc_type="sop", title="t",
                        product_id="p")


def test_folder_and_add_give_the_same_passages(empty_database, note):
    """The backend upload uses `add`; the start-up uses `run` on the folder. Both must cut alike."""
    import json

    (note.parent / "knowledge_base_metadata.json").write_text(json.dumps({"documents": [{
        "doc_id": "NOTE-1", "filename": note.name, "document_type": "SOP", "title": "Cooling note",
        "product_id": "x100", "access_level": "public", "revision": "1"}]}), encoding="utf-8")
    query = "SELECT chunk_id, chunk_text, content_hash, acl_role FROM kb.chunks ORDER BY chunk_id"
    env = {"DATABASE_URL_INGEST": empty_database, "EMBEDDER": "fake"}
    assert main(["run", "--corpus", str(note.parent)], env=env) == 0
    by_folder = rows(empty_database, query)
    with psycopg.connect(empty_database, autocommit=True) as conn:
        conn.execute("TRUNCATE kb.chunks, kb.documents")
    assert run_add(note, empty_database, access="public") == 0
    assert rows(empty_database, query) == by_folder and len(by_folder) == 2


def test_certificates_are_stored_and_a_change_reloads(empty_database, note, capsys):
    assert run_add(note, empty_database, "--certs", "HV-1, RAD-2;HV-1") == 0
    assert rows(empty_database, "SELECT required_certs FROM kb.documents") == [("HV-1;RAD-2",)]
    capsys.readouterr()
    assert run_add(note, empty_database, "--certs", "HV-1") == 0  # same file, other certificates
    assert "loaded 1" in capsys.readouterr().out
    assert rows(empty_database, "SELECT required_certs FROM kb.documents") == [("HV-1",)]
    assert run_add(note, empty_database, "--certs", "bad code!") == 2


def test_the_run_record_says_what_happened_to_each_document(empty_database, note, tmp_path):
    run_add(note, empty_database)
    run_add(note, empty_database)
    empty = tmp_path / "empty.txt"
    empty.write_text(" ", encoding="utf-8")
    run_add(empty, empty_database, doc_id="NOTE-2")
    query = "SELECT counts->'documents' FROM kb.ingestion_runs ORDER BY started_at"
    found = rows(empty_database, query)
    loaded, unchanged, failed = (r[0][0] for r in found)
    assert loaded == {"doc_id": "NOTE-1", "state": "loaded", "chunks": 2, "removed": 0,
                      "empty_sections": []}
    assert unchanged == {"doc_id": "NOTE-1", "state": "unchanged"}
    assert failed["state"] == "failed" and failed["stage"] == "parse"
    assert "no text" in failed["reason"]


def test_a_removed_document_stays_out_until_restored(empty_database, note, capsys):
    env = {"DATABASE_URL_INGEST": empty_database, "EMBEDDER": "fake"}
    run_add(note, empty_database)
    assert main(["remove", "NOTE-1"], env=env) == 0
    assert rows(empty_database, "SELECT status FROM kb.documents") == [("removed",)]
    assert main(["remove", "NOTE-1"], env=env) == 1  # already removed
    capsys.readouterr()
    assert run_add(note, empty_database, "--force") == 0  # a new load leaves it out
    assert "skipped 1" in capsys.readouterr().out
    assert rows(empty_database, "SELECT status FROM kb.documents") == [("removed",)]
    assert main(["restore", "NOTE-1"], env=env) == 0
    assert rows(empty_database, "SELECT status FROM kb.documents") == [("active",)]
    assert main(["restore", "NOPE"], env=env) == 1
