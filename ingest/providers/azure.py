"""Azure OpenAI Embedder (task 544). The deployment must be the one the backend searches with.

Errors leave here as EmbeddingError with the error's type only: a provider message can quote the
text that was sent.
"""

from collections.abc import Mapping

import openai

from ingest.providers.interface import DIMENSIONS, EmbeddingError

TIMEOUT_SECONDS = 30
# worth trying again: the network, a timeout, too many requests, a fault on Azure's side
TRANSIENT = (openai.APIConnectionError, openai.RateLimitError, openai.InternalServerError)


def _retry_after(exc: Exception) -> float | None:
    try:
        return float(exc.response.headers["retry-after"])
    except (AttributeError, KeyError, ValueError):
        return None


class AzureEmbedder:
    dimensions = DIMENSIONS
    is_fake = False

    def __init__(self, client, deployment: str, *, send_dimensions: bool = False):
        self.client = client
        self.deployment = deployment
        self.send_dimensions = send_dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        extra = {"dimensions": self.dimensions} if self.send_dimensions else {}
        try:
            reply = self.client.embeddings.create(model=self.deployment, input=texts, **extra)
        except openai.OpenAIError as exc:
            raise EmbeddingError(f"Azure embedding call failed ({type(exc).__name__})",
                                 transient=isinstance(exc, TRANSIENT),
                                 retry_after=_retry_after(exc)) from exc
        return [item.embedding for item in sorted(reply.data, key=lambda item: item.index)]


def from_env(env: Mapping[str, str]) -> AzureEmbedder:
    """The settings were checked for presence by load_settings."""
    if env["AZURE_OPENAI_EMBED_DIMENSIONS"] != str(DIMENSIONS):
        raise EmbeddingError(f"AZURE_OPENAI_EMBED_DIMENSIONS must be {DIMENSIONS} (contract C2)")
    client = openai.AzureOpenAI(
        azure_endpoint=env["AZURE_OPENAI_ENDPOINT"],
        api_key=env["AZURE_OPENAI_API_KEY"],
        api_version=env["AZURE_OPENAI_API_VERSION"],
        timeout=TIMEOUT_SECONDS,
        max_retries=0,  # one place retries: ingest/embedding
    )
    return AzureEmbedder(client, env["AZURE_OPENAI_EMBED_DEPLOYMENT"],
                         send_dimensions=env.get("AZURE_OPENAI_EMBED_SEND_DIMENSIONS") == "1")
