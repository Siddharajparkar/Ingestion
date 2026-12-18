"""One tiny paid call. Runs only when asked: AZURE_SMOKE=1 and the Azure settings."""

import pytest

from ingest.config import environment, load_settings
from ingest.embedding import create_embedder, embed_all

pytestmark = pytest.mark.skipif(environment().get("AZURE_SMOKE") != "1", reason="set AZURE_SMOKE=1")


def test_azure_gives_vectors_of_the_right_size():
    env = environment() | {"EMBEDDER": "azure"}
    vectors = embed_all(create_embedder(load_settings(env), env), ["made-up test text"])
    assert [len(v) for v in vectors] == [1536]
