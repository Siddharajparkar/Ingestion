"""Opt-in check on the real documents. Nothing of them is stored in the repo.

    set CORPUS_DIR=<folder with the PDFs>  and  DATASET_DIR=<folder with csv/>, then run pytest
"""

import csv
import os
from functools import cache
from pathlib import Path

import pytest

from ingest.chunking import RECORD, chunk_document
from ingest.loaders.metadata import load_documents
from ingest.parsers.pdf import parse
from ingest.tagging import CANARY_PREFIX, tag

CORPUS, DATASET = os.environ.get("CORPUS_DIR"), os.environ.get("DATASET_DIR")
pytestmark = pytest.mark.skipif(not (CORPUS and DATASET), reason="needs CORPUS_DIR and DATASET_DIR")


@cache
def documents() -> list:
    return [(d, parse(d)) for d in load_documents(Path(CORPUS))]


def parsed() -> set[tuple[str, str]]:
    return {(d.doc_id, s.section_ref) for d, sections in documents() for s in sections}


def pairs(name: str) -> set[tuple[str, str]]:
    with open(Path(DATASET) / "csv" / name, encoding="utf-8") as handle:
        return {(row["doc_id"], row["section_ref"]) for row in csv.DictReader(handle)}


def test_every_cited_section_is_found():
    cited = pairs("svc/root_cause_procedures.csv")
    assert len(cited) == 161
    assert sorted(cited - parsed()) == []


def test_every_section_of_the_dataset_list_is_found():
    assert sorted(pairs("kb/document_sections.csv") - parsed()) == []


def test_chunks_keep_the_size_and_lose_nothing():
    for doc, sections in documents():
        chunks, empty = chunk_document(doc, sections)
        assert empty == [] and max(len(c.text) for c in chunks) <= 1600
        for section in sections:
            mine = [c.text for c in chunks if c.section_ref == section.section_ref]
            everything = "\n".join(mine)
            assert all(line in everything for line in section.text.split("\n")[1:])
            assert all(sum(bool(RECORD.match(x)) for x in t.split("\n")) <= 1 for t in mine)


def test_only_restricted_chunks_carry_a_canary():
    for doc, sections in documents():
        for chunk in tag(chunk_document(doc, sections)[0]):
            assert (CANARY_PREFIX in chunk.text) == (doc.acl_role == "restricted")
