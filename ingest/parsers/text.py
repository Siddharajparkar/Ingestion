"""Markdown, plain text and HTML to sections, with the Python standard library only.

Same output as the PDF parser: sections with a number, a title and text that starts with the
heading, so the chunker treats an uploaded note exactly like a manual. Rules:
- a heading line (`#`..`######`, or an <h1>..<h6> in HTML) starts a section; text before the
  first heading is the first section and carries the document's title;
- section numbers are 1, 2, 3 in order, so every passage id (`doc:section:n`) is unique and valid;
- a line that starts with WARNING, DANGER or CAUTION gets the warning mark, so the chunker
  repeats it on top of every passage of its section (as it does for warnings in a PDF);
- a file with no text at all is an error, never an empty document.
"""

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from ingest.models import DocumentEntry, Section

HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
WARNING = re.compile(r"^\s*[*_>\- ]*\s*(WARNING|DANGER|CAUTION)\b", re.IGNORECASE)
BLOCK_TAGS = {
    "p", "div", "li", "tr", "br", "section", "article", "ul", "ol", "table", "pre", "blockquote",
}
SKIP_TAGS = {"script", "style", "head", "title"}
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


class TextError(Exception):
    """The file cannot be read as text. Converted to ParseError by the dispatcher."""


class _Html(HTMLParser):
    """HTML to markdown-like lines: headings become `## ...`, block tags become breaks."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self._skip += 1
        elif tag in HEADING_TAGS:
            self.parts.append("\n" + "#" * int(tag[1]) + " ")
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag in HEADING_TAGS or tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def read(path: str) -> str:
    try:
        raw = Path(path).read_bytes()
        text = raw.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise TextError(f"the file cannot be read as UTF-8 text ({type(exc).__name__})") from exc
    if "\x00" in text:
        raise TextError("the file holds binary data")
    if path.lower().endswith((".html", ".htm")):
        converter = _Html()
        converter.feed(text)
        text = "".join(converter.parts)
    return text


@dataclass
class _Open:
    title: str
    lines: list[str]


def _clean(line: str) -> str:
    line = re.sub(r"\s+", " ", line).strip()
    return f"⚠ {line}" if WARNING.match(line) and not line.startswith("⚠") else line


def sections_of(text: str, doc: DocumentEntry) -> list[Section]:
    opened: list[_Open] = [_Open(doc.title, [])]
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        heading = HEADING.match(raw)
        if heading:
            opened.append(_Open(re.sub(r"\s+", " ", heading[2]).strip(), []))
        elif raw.strip():
            opened[-1].lines.append(_clean(raw))
    sections = []
    for item in (o for o in opened if o.lines):
        ref = str(len(sections) + 1)
        body = "\n".join(item.lines)
        sections.append(Section(
            section_ref=ref, title=item.title, page_from=1, page_to=1,
            text=f"{ref} {item.title}\n{body}",  # starts with the heading, as a PDF section does
            has_warning="⚠" in body,
        ))
    return sections


def parse(doc: DocumentEntry) -> list[Section]:
    sections = sections_of(read(doc.path), doc)
    if not sections:
        raise TextError("no text found in the file")
    return sections
