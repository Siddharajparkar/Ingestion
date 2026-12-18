from pathlib import Path

import pytest

from ingest.cli import main
from ingest.config import Config, SettingsError, load_settings, read_env_file
from tests.corpus import entry, make_corpus


@pytest.fixture
def corpus(tmp_path: Path) -> Path:
    return make_corpus(tmp_path, entry("MAN-B"), entry("MAN-A", access_level="restricted"))


def test_default_config():
    assert (Config().chunk_size_tokens, Config().chunk_overlap) == (400, 0.15)


def test_dry_run_lists_documents_and_writes_nothing(corpus, capsys):
    before = sorted(corpus.iterdir())
    assert main(["run", "--dry-run", "--corpus", str(corpus)], env={}) == 0
    out = capsys.readouterr().out
    assert "2 documents" in out and out.index("MAN-A") < out.index("MAN-B")
    assert "restricted" in out and "engineer" in out
    assert "1 sections, 1 chunks" in out and "total: 2 chunks" in out
    assert sorted(corpus.iterdir()) == before


def test_dry_run_reports_a_bad_file_and_goes_on(corpus, capsys):
    (corpus / "MAN-A.pdf").write_bytes(b"%PDF-1.4 not really")
    assert main(["run", "--dry-run", "--corpus", str(corpus)], env={}) == 1
    out, err = capsys.readouterr()
    assert "MAN-A: the file cannot be read" in err and "total: 1 chunks" in out


def test_dry_run_of_one_document(corpus, capsys):
    assert main(["run", "--dry-run", "--doc", "MAN-B", "--corpus", str(corpus)], env={}) == 0
    assert "1 documents" in capsys.readouterr().out
    assert main(["run", "--dry-run", "--doc", "nope", "--corpus", str(corpus)], env={}) == 2


def test_validate_uses_the_corpus_setting(corpus, capsys):
    assert main(["validate"], env={"CORPUS_DIR": str(corpus)}) == 0
    assert "2 documents" in capsys.readouterr().out


@pytest.mark.parametrize(
    "argv, env",
    [
        (["run", "--dry-run"], {}),  # no folder given
        (["run", "--dry-run", "--corpus", "no-such-folder"], {}),
        (["validate"], {"EMBEDDER": "openai"}),
        (["validate"], {"EMBEDDER": "azure"}),  # Azure settings missing
        (["run"], {}),  # no corpus folder given
    ],
)
def test_wrong_input_exits_2(argv, env, capsys):
    assert main(argv, env=env) == 2
    assert capsys.readouterr().err.startswith("error:")


def test_empty_folder_exits_2(tmp_path):
    assert main(["run", "--dry-run", "--corpus", str(tmp_path)], env={}) == 2


def test_env_file_comments_and_quotes(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# a comment\nCORPUS_DIR=      # not set\nEMBEDDER=fake   # fake | azure\nX='a # b'\n"
    )
    assert read_env_file(env_file) == {"CORPUS_DIR": "", "EMBEDDER": "fake", "X": "a # b"}
    assert read_env_file(tmp_path / "missing") == {}


def test_settings_never_show_the_database_password():
    settings = load_settings({"DATABASE_URL_INGEST": "postgresql://ingest:s3cret@localhost/x"})
    assert "s3cret" not in repr(settings)
    with pytest.raises(SettingsError) as err:
        load_settings({"EMBEDDER": "azure", "AZURE_OPENAI_API_KEY": "s3cret"})
    assert "s3cret" not in str(err.value)


def test_validate_checks_the_database(empty_database, capsys):
    assert main(["validate"], env={"DATABASE_URL_INGEST": empty_database}) == 0
    assert "tables fit contract C2" in capsys.readouterr().out


@pytest.mark.parametrize(
    "url, message",
    [
        ("postgresql://ingest:s3cret@127.0.0.1:1/x", "cannot connect"),
        ("postgresql://ingest:s3cret@db.example.com/x", "Fake embedder"),
    ],
)
def test_validate_refuses_a_bad_database(url, message, capsys):
    assert main(["validate"], env={"DATABASE_URL_INGEST": url}) == 2
    err = capsys.readouterr().err
    assert message in err and "s3cret" not in err
