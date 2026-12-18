"""Task 672: the pinned C2 contract (contracts/kb_chunks.md) against the code and the pinned tables.

The backend repo has the matching test against its migrations
(tests/integration/test_kb_chunks_contract.py).
Both read the same machine-readable block, so a change on one side without the other fails a test.
"""

import json
import re
from pathlib import Path

import psycopg

from ingest import pipeline
from ingest.loaders.metadata import load_documents
from ingest.models import Chunk
from ingest.providers.fake import FakeEmbedder, FakeStore
from ingest.providers.interface import CHUNK_ID, DIMENSIONS
from tests.corpus import entry, make_corpus

CONTRACTS = Path(__file__).resolve().parents[1] / "contracts"
_TEXT = (CONTRACTS / "kb_chunks.md").read_text(encoding="utf-8")
C2 = json.loads(re.search(r"```json\n(.*?)```", _TEXT, re.S).group(1))


def test_version_file_and_contract_agree():
    assert (CONTRACTS / "VERSION").read_text().strip() == C2["version"]
    assert f"**Version:** {C2['version']}" in _TEXT


def test_chunk_id_rule_is_the_contract_rule():
    assert CHUNK_ID.pattern == C2["chunk_id"]["pattern"]
    assert CHUNK_ID.match(C2["chunk_id"]["example"])


def test_vector_size_is_the_contract_size():
    assert C2["columns"]["embedding"]["type"] == f"vector({DIMENSIONS})"


def test_every_required_field_is_filled_by_the_pipeline(tmp_path):
    corpus = make_corpus(tmp_path, entry("MAN-A"), entry("MAN-B", access_level="restricted"))
    store = FakeStore()
    pipeline.run(load_documents(corpus), FakeEmbedder(), store)
    assert store.chunks
    for chunk_id, (chunk, vector) in store.chunks.items():
        assert CHUNK_ID.match(chunk_id) and chunk_id.startswith(f"{chunk.doc_id}:")
        values = {
            "chunk_id": chunk.chunk_id, "doc_id": chunk.doc_id, "section_ref": chunk.section_ref,
            "chunk_text": chunk.text, "embedding": vector, "content_hash": chunk.content_hash,
            "acl_role": chunk.acl_role, "product_id": chunk.product_id,
        }
        assert set(C2["ingestion_required_fields"]) == set(values)
        assert all(values[f] not in (None, "") for f in C2["ingestion_required_fields"]), chunk_id
    fields = {"chunk_id", "doc_id", "section_ref", "acl_role", "product_id", "content_hash"}
    assert set(Chunk.__dataclass_fields__) >= fields


def test_pinned_tables_have_the_contract_columns_and_indexes(database_url):
    with psycopg.connect(database_url) as conn:
        cols = dict(conn.execute(
            "SELECT column_name, udt_name FROM information_schema.columns "
            "WHERE table_schema = 'kb' AND table_name = 'chunks'").fetchall())
        indexes = dict(conn.execute(
            "SELECT i.relname, am.amname FROM pg_class t JOIN pg_index x ON x.indrelid = t.oid "
            "JOIN pg_class i ON i.oid = x.indexrelid JOIN pg_am am ON am.oid = i.relam "
            "JOIN pg_namespace n ON n.oid = t.relnamespace "
            "WHERE n.nspname = 'kb' AND t.relname = 'chunks'").fetchall())
    assert set(cols) == set(C2["columns"])
    for name, spec in C2["columns"].items():
        want = spec["type"].split("(")[0]
        assert cols[name] == want, name
    for index in C2["indexes"]:
        assert indexes.get(index["name"]) == index["method"], index["name"]


def test_contract_lists_the_six_doc_types():
    assert C2["doc_types"] == ["manual", "sop", "bulletin", "resolved_case", "lesson", "image_case"]
