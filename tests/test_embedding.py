from types import SimpleNamespace

import httpx2 as httpx  # comes with openai
import openai
import pytest

from ingest.config import Settings
from ingest.embedding import create_embedder, embed_all
from ingest.providers.azure import AzureEmbedder
from ingest.providers.fake import FakeEmbedder
from ingest.providers.interface import DIMENSIONS, EmbeddingError

AZURE_ENV = {
    "AZURE_OPENAI_ENDPOINT": "https://made-up.example.invalid",
    "AZURE_OPENAI_API_KEY": "made-up-key",
    "AZURE_OPENAI_API_VERSION": "2024-10-21",
    "AZURE_OPENAI_EMBED_DEPLOYMENT": "embed",
    "AZURE_OPENAI_EMBED_DIMENSIONS": "1536",
}


class Flaky(FakeEmbedder):
    """Fails with the given errors first, then works. Remembers the batch sizes."""

    def __init__(self, *errors):
        self.errors, self.batches = list(errors), []

    def embed(self, texts):
        self.batches.append(len(texts))
        if self.errors:
            raise self.errors.pop(0)
        return super().embed(texts)


def test_batches_of_16_keep_the_order():
    texts = [f"text {i}" for i in range(40)]
    embedder = Flaky()
    assert embed_all(embedder, texts) == FakeEmbedder().embed(texts)
    assert embedder.batches == [16, 16, 8]
    assert embed_all(Flaky(), []) == []


def test_a_passing_fault_is_tried_again_with_growing_waits():
    busy = EmbeddingError("busy", transient=True)
    asked = EmbeddingError("busy", transient=True, retry_after=7)
    waits = []
    assert len(embed_all(Flaky(busy, busy, asked), ["a"], sleep=waits.append)) == 1
    assert waits == [2, 4, 7]


def test_it_gives_up_after_five_tries():
    embedder, waits = Flaky(*[EmbeddingError("busy", transient=True)] * 9), []
    with pytest.raises(EmbeddingError):
        embed_all(embedder, ["a"], sleep=waits.append)
    assert len(embedder.batches) == 5 and waits == [2, 4, 8, 16]


def test_a_lasting_fault_is_not_tried_again():
    embedder = Flaky(EmbeddingError("wrong key"))
    with pytest.raises(EmbeddingError, match="wrong key"):
        embed_all(embedder, ["a"], sleep=pytest.fail)
    assert embedder.batches == [1]


@pytest.mark.parametrize("vectors", [[], [[0.0] * 8]])
def test_a_wrong_answer_is_refused(vectors):
    embedder = SimpleNamespace(dimensions=DIMENSIONS, embed=lambda texts: vectors)
    with pytest.raises(EmbeddingError, match="did not return"):
        embed_all(embedder, ["a"])


def stub_client(reply=None, error=None):
    def create(**asked):
        if error:
            raise error
        stub.asked = asked
        return SimpleNamespace(data=reply)

    stub = SimpleNamespace(embeddings=SimpleNamespace(create=create), asked=None)
    return stub


def test_azure_returns_the_vectors_in_the_order_of_the_texts():
    reply = [SimpleNamespace(index=i, embedding=[float(i)]) for i in (1, 0)]
    client = stub_client(reply)
    assert AzureEmbedder(client, "embed").embed(["a", "b"]) == [[0.0], [1.0]]
    assert client.asked == {"model": "embed", "input": ["a", "b"]}
    AzureEmbedder(client, "embed", send_dimensions=True).embed(["a", "b"])
    assert client.asked["dimensions"] == DIMENSIONS


def status_error(kind, code, headers=None):
    request = httpx.Request("POST", "https://made-up.example.invalid")
    response = httpx.Response(code, request=request, headers=headers)
    return kind("SECRET DOCUMENT TEXT", response=response, body=None)


@pytest.mark.parametrize(
    "error, transient, wait",
    [
        (status_error(openai.RateLimitError, 429, {"retry-after": "3"}), True, 3),
        (status_error(openai.InternalServerError, 500), True, None),
        (openai.APITimeoutError(request=httpx.Request("POST", "https://x.invalid")), True, None),
        (status_error(openai.AuthenticationError, 401), False, None),
        (status_error(openai.BadRequestError, 400), False, None),
    ],
)
def test_azure_errors_are_sorted_and_hold_no_text(error, transient, wait):
    with pytest.raises(EmbeddingError) as caught:
        AzureEmbedder(stub_client(error=error), "embed").embed(["a"])
    assert (caught.value.transient, caught.value.retry_after) == (transient, wait)
    assert "SECRET" not in str(caught.value)


def test_the_setting_picks_the_embedder():
    assert create_embedder(Settings(), {}).is_fake
    azure = create_embedder(Settings(embedder="azure"), AZURE_ENV)
    assert not azure.is_fake and azure.deployment == "embed"
    with pytest.raises(EmbeddingError, match="must be 1536"):
        create_embedder(Settings(embedder="azure"),
                        AZURE_ENV | {"AZURE_OPENAI_EMBED_DIMENSIONS": "3072"})
