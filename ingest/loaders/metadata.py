"""The document list: knowledge_base_metadata.json in the corpus folder is the manifest.

Anything unclear stops the run before a single write: a file without an entry, an entry without a
file, a repeated id, a missing field or an access label we do not know.
"""

import hashlib
import json
import re
from pathlib import Path

from ingest.models import DocumentEntry

METADATA_FILE = "knowledge_base_metadata.json"
DOC_TYPES = {"Service Manual": "manual", "SOP": "sop", "Service Bulletin": "bulletin"}
# M1, D-089: customers read no documents, so "public" means engineers and staff here.
# "restricted" is for certified engineers and leads; the backend checks the certificate (BD-5).
ACCESS_ROLES = {"public": "engineer", "restricted": "restricted"}
# `add` (one file, from the backend upload) also knows the stored names and the lead-only level
ADD_ACCESS_ROLES = {
    "public": "engineer", "engineer": "engineer", "restricted": "restricted", "lead": "lead",
}
FILE_SUFFIXES = (".pdf", ".md", ".markdown", ".txt", ".html", ".htm")
REQUIRED = ("doc_id", "filename", "document_type", "title", "product_id", "access_level")
DOC_ID = re.compile(r"^[A-Za-z0-9_.-]+$")  # it becomes the first part of every chunk id
CERT = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")


class ManifestError(Exception):
    pass


def certificates(value) -> str:
    """Certificate codes as one ';'-separated text. Takes a list or a text with ; or , between."""
    if not value:
        return ""
    parts = value if isinstance(value, list) else re.split(r"[;,]", str(value))
    codes = []
    for part in parts:
        code = str(part).strip()
        if not code:
            continue
        if not CERT.match(code):
            raise ManifestError(f"bad certificate code {code!r}")
        if code not in codes:
            codes.append(code)
    return ";".join(codes)


def _entry(corpus: Path, raw: dict) -> DocumentEntry:
    doc_id = raw.get("doc_id") or "?"
    missing = [name for name in REQUIRED if not raw.get(name)]
    version = raw.get("revision") or raw.get("date")  # "version" there is the product's version
    if not version:
        missing.append("revision or date")
    if missing:
        raise ManifestError(f"{doc_id}: missing {', '.join(missing)}")
    if not DOC_ID.match(doc_id):
        raise ManifestError(f"{doc_id}: the id may hold only letters, digits, _ . -")
    if raw["document_type"] not in DOC_TYPES:
        raise ManifestError(f"{doc_id}: unknown document type {raw['document_type']!r}")
    if raw["access_level"] not in ACCESS_ROLES:  # never fall back to a readable default
        raise ManifestError(f"{doc_id}: unknown access level {raw['access_level']!r}")
    name = raw["filename"]
    if Path(name).name != name:
        raise ManifestError(f"{doc_id}: filename must be a plain file name")
    path = corpus / name
    if not path.is_file():
        raise ManifestError(f"{doc_id}: file not found: {name}")
    return DocumentEntry(
        doc_id=doc_id,
        path=str(path),
        doc_type=DOC_TYPES[raw["document_type"]],
        title=raw["title"],
        product_id=raw["product_id"],
        acl_role=ACCESS_ROLES[raw["access_level"]],
        version=str(version),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        required_certs=certificates(raw.get("required_certs")),
    )


def load_documents(corpus: Path) -> list[DocumentEntry]:
    listing = corpus / METADATA_FILE
    if not listing.is_file():
        raise ManifestError(f"{METADATA_FILE} is not in {corpus}")
    try:
        raw = json.loads(listing.read_text(encoding="utf-8-sig"))["documents"]
        documents = [_entry(corpus, item) for item in raw]
    except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError, AttributeError) as exc:
        raise ManifestError(f"{METADATA_FILE} cannot be read: {type(exc).__name__}") from exc
    if not documents:
        raise ManifestError(f"{METADATA_FILE} lists no documents")
    for label, values in (("doc_id", [d.doc_id for d in documents]),
                          ("filename", [Path(d.path).name.lower() for d in documents])):
        twice = sorted({v for v in values if values.count(v) > 1})
        if twice:
            raise ManifestError(f"{label} listed twice: {', '.join(twice)}")
    listed = {Path(d.path).resolve() for d in documents}
    extra = sorted(p.name for p in corpus.rglob("*.pdf") if p.resolve() not in listed)
    if extra:
        raise ManifestError(f"files without an entry: {', '.join(extra)}")
    return sorted(documents, key=lambda d: d.doc_id)


def entry_from_file(path: Path, *, doc_id: str, doc_type: str, title: str, product_id: str,
                    access: str = "engineer", version: str = "1",
                    required_certs: str = "") -> DocumentEntry:
    """A document entry for one file, checked the same way as a manifest entry. Used by `add`."""
    problems = []
    if not DOC_ID.match(doc_id or ""):
        problems.append("the id may hold only letters, digits, _ . -")
    if doc_type not in DOC_TYPES.values():
        known = ", ".join(DOC_TYPES.values())
        problems.append(f"unknown document type {doc_type!r} (use {known})")
    if access not in ADD_ACCESS_ROLES:  # never fall back to a readable default
        problems.append(f"unknown access level {access!r} (use {', '.join(ADD_ACCESS_ROLES)})")
    if not (title or "").strip():
        problems.append("a title is required")
    if not (product_id or "").strip():
        problems.append("a product is required")
    if not (version or "").strip():
        problems.append("a version is required")
    if Path(path).suffix.lower() not in FILE_SUFFIXES:
        problems.append(f"the file must end in {', '.join(FILE_SUFFIXES)}")
    if not Path(path).is_file():
        problems.append("the file was not found")
    try:
        certs = certificates(required_certs)
    except ManifestError as exc:
        problems.append(str(exc))
    if problems:
        raise ManifestError(f"{doc_id or '?'}: " + "; ".join(problems))
    return DocumentEntry(
        doc_id=doc_id, path=str(path), doc_type=doc_type, title=title.strip(),
        product_id=product_id.strip(),
        acl_role=ADD_ACCESS_ROLES[access], version=str(version).strip(),
        sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        required_certs=certs,
    )
