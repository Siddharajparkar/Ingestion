import re
from dataclasses import replace

import pytest

from ingest.models import Chunk
from ingest.tagging import TaggingError, tag

# the backend's pattern (copilot/verify.py): a token it cannot read is a token that does nothing
BACKEND_CANARY = re.compile(r"FSA-CANARY-([A-Za-z]+)-[0-9A-Fa-f]{8}")


def chunk(n: int = 0, acl_role: str = "restricted", text: str = "Open the cover.") -> Chunk:
    return Chunk(f"DOC-1:2.1:{n}", "DOC-1", "2.1", text, acl_role, "x100", "h")


def test_restricted_chunks_end_with_a_canary_the_backend_reads():
    first, second = tag([chunk(0), chunk(1)])
    tokens = [c.text.rsplit("\n", 1)[1] for c in (first, second)]
    assert all(BACKEND_CANARY.fullmatch(t) for t in tokens) and tokens[0] != tokens[1]
    assert BACKEND_CANARY.search(first.text)[1] == "RESTRICTED"
    assert first.text.startswith("Open the cover.\n") and first.content_hash != "h"
    assert tag([chunk(0), chunk(1)]) == [first, second]  # a re-run gives the same tokens


def test_engineer_chunks_are_left_alone():
    assert tag([chunk(acl_role="engineer")]) == [chunk(acl_role="engineer")]


@pytest.mark.parametrize(
    "bad, message",
    [
        (chunk(acl_role=""), "unknown access label"),
        (chunk(acl_role="public"), "unknown access label"),
        (replace(chunk(), product_id=""), "no product"),
        (chunk(text="FSA-CANARY-RESTRICTED-00000000"), "already holds"),
    ],
)
def test_a_bad_chunk_stops_the_document(bad, message):
    with pytest.raises(TaggingError, match=message):
        tag([chunk(5), bad])
