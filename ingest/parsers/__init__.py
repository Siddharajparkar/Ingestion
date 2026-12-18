"""Parsers: a file to sections with section_ref. PDF has its own; text formats share one."""

from pathlib import Path

from ingest.models import DocumentEntry, Section
from ingest.parsers import pdf, text
from ingest.parsers.pdf import ParseError

TEXT_SUFFIXES = (".md", ".markdown", ".txt", ".html", ".htm")
SUPPORTED_SUFFIXES = (".pdf", *TEXT_SUFFIXES)


def parse(doc: DocumentEntry) -> list[Section]:
    """Choose the parser by the file's ending. A problem leaves as ParseError (safe message)."""
    suffix = Path(doc.path).suffix.lower()
    if suffix == ".pdf":
        return pdf.parse(doc)
    if suffix in TEXT_SUFFIXES:
        try:
            return text.parse(doc)
        except text.TextError as exc:
            raise ParseError(f"{doc.doc_id}: {exc}") from exc
    raise ParseError(f"{doc.doc_id}: {suffix or 'this file type'} is not supported "
                     f"(use {', '.join(SUPPORTED_SUFFIXES)})")


__all__ = ["ParseError", "SUPPORTED_SUFFIXES", "TEXT_SUFFIXES", "parse"]
