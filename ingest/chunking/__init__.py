"""Sections to chunks of about 400 tokens. A chunk never crosses a section.

Cut by meaning first, by size second:
- one fault record ("Error E200 — ...") per chunk, so one fault's fix never sits next to another's;
- only whole lines are cut, and a wrapped sentence or step stays together;
- every piece says what it is about (document, product, section) and repeats the section's
  warnings, its fault record's title and its table's first row;
- 15% overlap between pieces of the same text, never from one fault record into the next.
"""

import hashlib
import re

from ingest.config import Config
from ingest.models import Chunk, DocumentEntry, Section

CHARS_PER_TOKEN = 4  # an estimate, so no tokenizer package is needed
RECORD = re.compile(r"^Error \S+ — ")
ITEM = re.compile(r"^(Error \S+ — |Step \d+\.|\d{1,2}\. |\(\d+\) |- |⚠|[A-Z][\w /]{1,30}:)")
SENTENCE_END = (".", "!", "?", ":")


def estimate_tokens(text: str) -> int:
    return len(text) // CHARS_PER_TOKEN


def _blocks(lines: list[str]) -> list[list[str]]:
    """Lines that belong together: a sentence or list item with the lines it wraps onto."""
    blocks: list[list[str]] = []
    for line in lines:
        previous = blocks[-1][-1] if blocks else ""
        wrapped = (
            previous
            and not previous.endswith(SENTENCE_END)
            and " | " not in previous
            and " | " not in line
            and not ITEM.match(line)
            and not RECORD.match(previous)
        )
        if wrapped:
            blocks[-1].append(line)
        else:
            blocks.append([line])
    return blocks


def _by_words(line: str, size: int) -> list[str]:
    """Only for a line longer than a whole chunk."""
    parts = [""]
    for word in line.split():
        while len(word) > size:
            parts.append(word[:size])
            word = word[size:]
        if parts[-1] and len(parts[-1]) + 1 + len(word) > size:
            parts.append(word)
        else:
            parts[-1] = f"{parts[-1]} {word}".strip()
    return [p for p in parts if p]


def _length(lines: list[str]) -> int:
    return sum(len(line) + 1 for line in lines)


def _pack(lines: list[str], size: int, overlap: int) -> tuple[list[str], list[tuple[int, int]]]:
    """The lines (huge ones cut) and the (start, end) of each piece of at most `size` characters."""
    units: list[list[str]] = []  # what must not be cut, unless it is bigger than a chunk
    for block in _blocks(lines):
        if _length(block) <= size:
            units.append(block)
        else:
            units += [[part] for line in block for part in _by_words(line, size - 1)]
    pieces, first = [], 0  # positions in `units`
    for last in range(1, len(units)):
        if _length(sum(units[first : last + 1], [])) <= size:
            continue
        pieces.append((first, last))
        back = last  # repeat the last whole units of the piece just closed
        while back - 1 > first and _length(sum(units[back - 1 : last], [])) <= overlap:
            back -= 1
        first = back if _length(sum(units[back : last + 1], [])) <= size else last
    if units:
        pieces.append((first, len(units)))
    at = [sum(len(u) for u in units[:n]) for n in range(len(units) + 1)]  # unit -> line
    return sum(units, []), [(at[a], at[b]) for a, b in pieces]


def _table_head(lines: list[str], at: int) -> str | None:
    """The first row of the table that line `at` is in the middle of."""
    if " | " not in lines[at]:
        return None
    first = at
    while first > 0 and " | " in lines[first - 1]:
        first -= 1
    return lines[first] if first < at else None


def _warnings(lines: list[str]) -> list[str]:
    """Lines marked ⚠, each with the rest of its sentence."""
    found = []
    for block in _blocks(lines):
        if block[0].startswith("⚠"):
            found.append(" ".join(block))
    return list(dict.fromkeys(found))


def _groups(lines: list[str]) -> list[list[str]]:
    """One group per fault record; text before the first record joins it."""
    starts = [n for n, line in enumerate(lines) if RECORD.match(line)]
    cuts = [0, *starts[1:], len(lines)]
    return [lines[a:b] for a, b in zip(cuts, cuts[1:], strict=False)]


def _is_heading(line: str, doc: DocumentEntry, section: Section) -> bool:
    ref, title = section.section_ref, section.title
    forms = (f"{ref} {title}", f"{ref}. {title}", f"chapter {ref} {title}",
             f"{doc.title} - {title}")
    return line.rstrip(":").lower() in {f.lower() for f in forms}


def split_section(doc: DocumentEntry, section: Section, config: Config) -> list[str]:
    """The chunk texts of one section. No text, no chunk."""
    lines = [line for line in section.text.split("\n") if line.strip()]
    if lines and _is_heading(lines[0], doc, section):
        lines = lines[1:]  # the context line says it
    if not lines:
        return []
    name = section.title if section.title != doc.title else ""
    ref = section.section_ref if section.section_ref[0].isdigit() else ""
    where = " ".join(x for x in (ref, name) if x)
    context = f"[{doc.title} ({doc.product_id})" + (f" | {where}]" if where else "]")
    size = config.chunk_size_tokens * CHARS_PER_TOKEN
    overlap = int(size * config.chunk_overlap)
    warnings = _warnings(lines)

    bodies = []
    for group in _groups(lines):
        record = next((line for line in group if RECORD.match(line)), None)
        # keep room for what may be repeated on top of a piece
        head = max((len(x) for x in group if " | " in x), default=0)
        extra = _length([context, *warnings]) + head + len(record or "") + 2
        room = max(size - extra, size // 4)
        flat, pieces = _pack(group, room, overlap)
        for start, end in pieces:
            piece = flat[start:end]
            top = [w for w in warnings if w not in " ".join(piece)]
            if record and record not in piece:
                top.append(record)
            row = _table_head(flat, start)
            if row:
                top.append(row)
            bodies.append("\n".join([context, *top, *piece]))
    return bodies


def chunk_document(
    doc: DocumentEntry, sections: list[Section], config: Config | None = None
) -> tuple[list[Chunk], list[str]]:
    """All chunks of one document, and the sections that gave none."""
    config = config or Config()
    chunks, empty = [], []
    for section in sections:
        texts = split_section(doc, section, config)
        if not texts:
            empty.append(section.section_ref)
        for n, text in enumerate(texts):
            tagged = f"{text}\n{doc.acl_role}\n{doc.product_id}"
            digest = hashlib.sha256(tagged.encode()).hexdigest()
            chunk_id = f"{doc.doc_id}:{section.section_ref}:{n}"
            chunks.append(Chunk(chunk_id, doc.doc_id, section.section_ref, text, doc.acl_role,
                                doc.product_id, digest))
    return chunks, empty
