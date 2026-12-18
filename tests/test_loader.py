import json

import pytest

from ingest.loaders.metadata import ManifestError, load_documents
from tests.corpus import entry, make_corpus


def test_every_document_once_with_its_type_and_role(tmp_path):
    make_corpus(
        tmp_path,
        entry("SB-1", document_type="Service Bulletin", access_level="restricted", revision=None,
              date="2026-10-14"),
        entry("SOP-1", document_type="SOP"),
        entry("MAN-1"),
    )
    docs = load_documents(tmp_path)
    assert [(d.doc_id, d.doc_type, d.acl_role, d.version) for d in docs] == [
        ("MAN-1", "manual", "engineer", "Rev. A"),  # "public" is not for customers
        ("SB-1", "bulletin", "restricted", "2026-10-14"),
        ("SOP-1", "sop", "engineer", "Rev. A"),
    ]
    assert len({d.sha256 for d in docs}) == 3


@pytest.mark.parametrize(
    "change, message",
    [
        ({"access_level": "secret"}, "unknown access level"),
        ({"access_level": ""}, "missing access_level"),
        ({"product_id": None}, "missing product_id"),
        ({"revision": None}, "revision or date"),
        ({"document_type": "Memo"}, "unknown document type"),
        ({"doc_id": "bad id"}, "only letters"),
    ],
)
def test_a_bad_entry_stops_the_run(tmp_path, change, message):
    make_corpus(tmp_path, entry("MAN-1") | change)
    with pytest.raises(ManifestError, match=message):
        load_documents(tmp_path)


def test_repeated_id_missing_file_extra_file(tmp_path):
    make_corpus(tmp_path, entry("MAN-1"), entry("MAN-1", filename="other.pdf"))
    with pytest.raises(ManifestError, match="listed twice"):
        load_documents(tmp_path)

    make_corpus(tmp_path, entry("MAN-1"))
    (tmp_path / "other.pdf").unlink()
    (tmp_path / "stray.pdf").write_bytes(b"%PDF")
    with pytest.raises(ManifestError, match="without an entry: stray.pdf"):
        load_documents(tmp_path)

    (tmp_path / "stray.pdf").unlink()
    (tmp_path / "MAN-1.pdf").unlink()
    with pytest.raises(ManifestError, match="file not found"):
        load_documents(tmp_path)


def test_a_file_outside_the_folder_is_refused(tmp_path):
    folder = tmp_path / "corpus"
    folder.mkdir()
    (tmp_path / "outside.pdf").write_bytes(b"%PDF")
    listing = {"documents": [entry("MAN-1", filename="../outside.pdf")]}
    (folder / "knowledge_base_metadata.json").write_text(json.dumps(listing))
    with pytest.raises(ManifestError, match="plain file name"):
        load_documents(folder)


@pytest.mark.parametrize("content", [None, "not json", "[]", '{"documents": []}'])
def test_a_missing_or_broken_list(tmp_path, content):
    if content is not None:
        (tmp_path / "knowledge_base_metadata.json").write_text(content)
    with pytest.raises(ManifestError):
        load_documents(tmp_path)
