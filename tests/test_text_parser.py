"""Markdown, text and HTML files: same sections as a PDF would give."""

from pathlib import Path

import pytest

from ingest.chunking import chunk_document
from ingest.loaders.metadata import entry_from_file
from ingest.models import DocumentEntry
from ingest.parsers import ParseError, parse
from ingest.tagging import tag


def make(tmp_path: Path, name: str, body: str | bytes, **changes) -> DocumentEntry:
    path = tmp_path / name
    path.write_bytes(body if isinstance(body, bytes) else body.encode("utf-8"))
    fields = {"doc_id": "NOTE-1", "doc_type": "sop", "title": "Cooling note", "product_id": "x100"}
    return entry_from_file(path, **(fields | changes))


def test_headings_become_numbered_sections(tmp_path):
    body = "Intro line.\n\n# Cooling\nCheck the fan.\n\n## Filters\nClean them.\n"
    doc = make(tmp_path, "note.md", body)
    sections = parse(doc)
    assert [s.section_ref for s in sections] == ["1", "2", "3"]
    assert [s.title for s in sections] == ["Cooling note", "Cooling", "Filters"]
    assert sections[1].text == "2 Cooling\nCheck the fan."


def test_text_before_a_heading_is_not_lost(tmp_path):
    sections = parse(make(tmp_path, "note.txt", "Just some words\nand more words"))
    assert len(sections) == 1
    assert "Just some words" in sections[0].text and "and more words" in sections[0].text


def test_a_warning_line_gets_the_warning_mark(tmp_path):
    body = "# Power\nWARNING: switch off the mains.\nThen open the cover."
    sections = parse(make(tmp_path, "note.md", body))
    assert "⚠ WARNING: switch off the mains." in sections[0].text
    assert sections[0].has_warning


def test_html_headings_and_scripts(tmp_path):
    page = ("<html><head><title>x</title></head><body><script>var a=1;</script>"
            "<h1>Belt</h1><p>Check tension.</p></body></html>")
    sections = parse(make(tmp_path, "note.html", page))
    assert sections[0].title == "Belt"
    assert "Check tension." in sections[0].text and "var a" not in sections[0].text


def test_an_empty_file_is_an_error(tmp_path):
    with pytest.raises(ParseError, match="no text"):
        parse(make(tmp_path, "empty.md", "\n\n   \n"))


def test_binary_and_wrong_encoding_are_errors(tmp_path):
    with pytest.raises(ParseError, match="UTF-8"):
        parse(make(tmp_path, "bad.txt", b"\xff\xfe\x00abc"))


def test_unknown_file_type_is_refused(tmp_path):
    path = tmp_path / "note.docx"
    path.write_bytes(b"x")
    with pytest.raises(Exception, match="the file must end in"):
        entry_from_file(path, doc_id="D", doc_type="sop", title="t", product_id="p")


def test_a_text_document_goes_through_the_chunker(tmp_path):
    body = "# Cooling\nWARNING: hot.\n" + "Check the fan blades carefully. " * 80
    doc = make(tmp_path, "note.md", body)
    sections = parse(doc)
    chunks, empty = chunk_document(doc, sections)
    chunks = tag(chunks)
    assert len(chunks) > 1 and not empty
    assert all(c.chunk_id.startswith("NOTE-1:1:") for c in chunks)
    assert all("⚠ WARNING: hot." in c.text for c in chunks)  # repeated on every piece
