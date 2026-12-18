"""Access, product and canary tags: the last step before a chunk is embedded.

acl_role and product_id come with the document. This step refuses anything it does not know
(never "public" by default) and ends each restricted chunk with a canary token: if a caller who may
not read it ever sees the token, something leaked. The backend reads the role in it (D-077).
"""

import hashlib
from dataclasses import replace

from ingest.models import Chunk

# customers read no documents (D-089); "lead" is for the lead only
ACL_ROLES = ("engineer", "restricted", "lead")
CANARY_PREFIX = "FSA-CANARY-"


class TaggingError(Exception):
    pass


def canary(chunk_id: str, acl_role: str) -> str:
    """The same chunk gets the same token on every run, so a re-run changes nothing."""
    return f"{CANARY_PREFIX}{acl_role.upper()}-{hashlib.sha256(chunk_id.encode()).hexdigest()[:8]}"


def tag(chunks: list[Chunk]) -> list[Chunk]:
    """Checked chunks; restricted ones get a canary and a new hash. A bad one stops its document."""
    out = []
    for c in chunks:
        if c.acl_role not in ACL_ROLES:
            raise TaggingError(f"{c.chunk_id}: unknown access label {c.acl_role!r}")
        if not c.product_id:
            raise TaggingError(f"{c.chunk_id}: no product")
        if CANARY_PREFIX in c.text:  # a look-alike in a document would confuse the leak check
            raise TaggingError(f"{c.chunk_id}: the text already holds a canary token")
        if c.acl_role == "restricted":
            text = f"{c.text}\n{canary(c.chunk_id, c.acl_role)}"
            digest = hashlib.sha256(f"{text}\n{c.acl_role}\n{c.product_id}".encode()).hexdigest()
            c = replace(c, text=text, content_hash=digest)
        out.append(c)
    return out
