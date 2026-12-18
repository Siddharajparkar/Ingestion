"""Texts to vectors: batches of 16, with retry and growing waits.

All or nothing: if one batch cannot be embedded the caller gets an error and writes nothing of that
document.
"""

import time
from collections.abc import Callable, Mapping

from ingest.config import Config, Settings
from ingest.providers import azure
from ingest.providers.fake import FakeEmbedder
from ingest.providers.interface import Embedder, EmbeddingError

TRIES = 5
FIRST_WAIT, LONGEST_WAIT = 2.0, 60.0  # seconds


def embedder_name(settings: Settings, env: Mapping[str, str]) -> str:
    """Which model makes the vectors. Stored with every run, so two models are never mixed."""
    if settings.embedder == "azure":
        return f"azure:{env.get('AZURE_OPENAI_EMBED_DEPLOYMENT', '')}"
    return settings.embedder


def create_embedder(settings: Settings, env: Mapping[str, str]) -> Embedder:
    return azure.from_env(env) if settings.embedder == "azure" else FakeEmbedder()


def _one_batch(embedder: Embedder, batch: list[str], sleep: Callable[[float], None]):
    for attempt in range(1, TRIES + 1):
        try:
            vectors = embedder.embed(batch)
            break
        except EmbeddingError as exc:
            if not exc.transient or attempt == TRIES:
                raise
            wait = exc.retry_after or FIRST_WAIT * 2 ** (attempt - 1)
            sleep(min(wait, LONGEST_WAIT))
    if len(vectors) != len(batch) or any(len(v) != embedder.dimensions for v in vectors):
        raise EmbeddingError(f"the model did not return {len(batch)} vectors of "
                             f"{embedder.dimensions} numbers (check the deployment)")
    return vectors


def embed_all(
    embedder: Embedder, texts: list[str], config: Config | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[list[float]]:
    """One vector per text, in the same order."""
    size = (config or Config()).embed_batch_size
    vectors: list[list[float]] = []
    for at in range(0, len(texts), size):
        vectors += _one_batch(embedder, texts[at : at + size], sleep)
    return vectors
