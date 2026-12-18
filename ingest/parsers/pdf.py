"""PDF to sections (section_ref, title, pages, text). Rules from Phase 0 (05_DESIGN_NOTE.md)."""

import re
from dataclasses import dataclass, replace

import pdfplumber

from ingest.models import DocumentEntry, Section

TOP_MARGIN, BOTTOM_MARGIN = 45, 55  # points; page headers and footers live there
WARNING_WORDS = re.compile(r"\b(WARNING|DANGER|CAUTION)\b")
CHAPTER = re.compile(r"^Chapter (\d{1,2}) (.+)")
MANUAL_HEADING = re.compile(r"^(\d{1,2}\.\d{1,2}) (.+)")
SOP_HEADING = re.compile(r"^(\d{1,2})\. ([A-Z][^a-z]{3,}?):?$")
DOT_LEADERS = re.compile(r"(\.\s?){6,}")  # lines of a Contents page
# a log code such as DET_X_AR | M_NO_DATA that a narrow table cell broke in two
WRAPPED_CODE = re.compile(r"(\S*_\S*)\n(?=[A-Z0-9_]+(?:\s|$))")


class ParseError(Exception):
    pass


@dataclass(frozen=True)
class Line:
    page: int
    top: float
    text: str
    size: float = 0.0
    bold: bool = False
    table: bool = False
    italic: bool = False


def _upright(obj: dict) -> bool:
    """False for rotated letters: the big RESTRICTED watermark."""
    return obj.get("object_type") != "char" or abs(obj["matrix"][1]) < 0.01


def _clean(text: str) -> str:
    # NUL is the warning sign the font cannot name (PostgreSQL also refuses it)
    return re.sub(r"\(cid:\d+\)", "-", text.replace("\x00", "⚠")).strip()


def _cell(value: str | None) -> str:
    """A table cell on one line."""
    return _clean(" ".join(WRAPPED_CODE.sub(r"\1", value or "").split()))


def _inside(obj: dict, box: tuple) -> bool:
    x, y = (obj["x0"] + obj["x1"]) / 2, (obj["top"] + obj["bottom"]) / 2
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def _page_lines(page, number: int) -> list[Line]:
    """Text lines and table rows of one page, top to bottom."""
    page = page.filter(_upright)
    tables, boxes = [], []
    for table in sorted(page.find_tables(), key=lambda t: t.bbox[1]):
        if not any(_inside_box(table.bbox, box) for box in boxes):  # a box inside a box
            tables.append(table)
            boxes.append(table.bbox)
    lines = []
    for table in tables:
        for offset, row in enumerate(table.extract()):
            cells = [_cell(cell) for cell in row]
            if any(cells):
                text = " | ".join(c for c in cells if c)
                lines.append(Line(number, table.bbox[1] + offset * 0.01, text, table=True))
    rest = page.filter(
        lambda o: o.get("object_type") != "char" or not any(_inside(o, b) for b in boxes)
    )
    for line in rest.extract_text_lines(return_chars=True):
        first = line["chars"][0]
        text = line["text"]
        if "Dingbats" in first["fontname"]:  # a bullet sign
            text = "- " + text[len(first["text"]):].strip()
        lines.append(Line(number, line["top"], _clean(text), round(first["size"], 1),
                          "Bold" in first["fontname"], italic="Italic" in first["fontname"]))
    lines.sort(key=lambda x: x.top)
    return [x for x in lines if TOP_MARGIN <= x.top <= page.height - BOTTOM_MARGIN and x.text]


def _inside_box(inner: tuple, outer: tuple) -> bool:
    return (inner[0] >= outer[0] - 1 and inner[1] >= outer[1] - 1
            and inner[2] <= outer[2] + 1 and inner[3] <= outer[3] + 1)


def _drop_repeated(pages: list[list[Line]]) -> list[list[Line]]:
    """Remove lines that stand at the same height on every page (running headers and footers)."""
    if len(pages) < 2:
        return pages
    def key(line: Line) -> tuple:
        return re.sub(r"\d+", "#", line.text), round(line.top / 3)
    repeated = set.intersection(*[{key(line) for line in page} for page in pages])
    return [[line for line in page if key(line) not in repeated] for page in pages]


class _Builder:
    """Collects lines under the current heading."""

    def __init__(self, doc_id: str):
        self.doc_id = doc_id
        self.sections: list[tuple[str, str, list[Line]]] = []

    def start(self, ref: str, title: str, heading: Line) -> None:
        if any(r == ref for r, _, _ in self.sections):
            raise ParseError(f"{self.doc_id}: section {ref} appears twice")
        self.sections.append((ref, title, [heading]))

    def add(self, line: Line) -> None:
        if not self.sections:
            self.sections.append(("0", "Front matter", []))
        self.sections[-1][2].append(line)

    def build(self) -> list[Section]:
        out = []
        for ref, title, lines in self.sections:
            if ref != "0" and len(lines) < 2:  # a heading with nothing under it
                continue
            if lines:
                out.append(_section(ref, title, lines))
        return out


def _section(ref: str, title: str, lines: list[Line]) -> Section:
    text = "\n".join(line.text for line in lines)
    return Section(ref, title, lines[0].page, lines[-1].page, text,
                   any(line.table for line in lines), bool(WARNING_WORDS.search(text)))


def _manual(doc: DocumentEntry, pages: list[list[Line]]) -> list[Section]:
    builder = _Builder(doc.doc_id)
    heading_size = None  # set while the last line was a heading, to join a wrapped title
    for page in pages:
        if sum(bool(DOT_LEADERS.search(x.text)) for x in page) >= 3:
            continue  # a Contents page only repeats the headings
        for line in page:
            chapter = CHAPTER.match(line.text) if line.bold and line.size >= 16 else None
            numbered = MANUAL_HEADING.match(line.text) if line.bold else None
            if chapter:
                builder.start(chapter[1], chapter[2], line)
                heading_size = line.size
            elif numbered and 12.5 <= line.size <= 13.5:
                builder.start(numbered[1], numbered[2], line)
                heading_size = line.size
            else:
                if heading_size and line.bold and line.size == heading_size and builder.sections:
                    ref, title, lines = builder.sections[-1]
                    builder.sections[-1] = (ref, f"{title} {line.text}", lines)
                    lines[0] = replace(lines[0], text=f"{lines[0].text} {line.text}")
                    continue
                builder.add(line)
                heading_size = None
    sections = builder.build()
    if not any("." in s.section_ref for s in sections):
        return _by_page(doc, pages)  # not our manual layout, for example a lead's own PDF
    return sections


def _sop(doc: DocumentEntry, pages: list[list[Line]]) -> list[Section]:
    builder = _Builder(doc.doc_id)
    number = 0
    for line in (x for page in _drop_repeated(pages) for x in page):
        heading = SOP_HEADING.match(line.text) if line.bold else None
        if heading and int(heading[1]) == number + 1:
            number += 1
            builder.start(heading[1], heading[2].title(), line)
        else:
            builder.add(line)
    if not number:
        return _by_page(doc, pages)  # not our SOP layout
    return builder.build()


def _by_page(doc: DocumentEntry, pages: list[list[Line]]) -> list[Section]:
    """For a PDF without the numbered headings of our manuals and SOPs: one section per page,
    named after the document and the page, so a passage still says where it came from."""
    sections = []
    for page in _drop_repeated(pages):
        if not page:
            continue
        number = page[0].page
        section = _section(f"p{number}", f"{doc.title}, page {number}", page)
        sections.append(replace(section, text=f"{doc.title}, page {number}\n{section.text}"))
    if not sections:
        raise ParseError(f"{doc.doc_id}: no text found in the file")
    return sections


def _precaution(lines: list[Line]) -> tuple[list[Line], Line | None]:
    """The bold italic box above Step 1, made into one line marked as a warning."""
    first = next((n for n, x in enumerate(lines) if x.text.startswith("Step 1.")), 0)
    box = [x for x in lines[:first] if x.bold and x.italic]
    if not box:
        return lines, None
    warning = replace(box[0], text="⚠ " + " ".join(x.text for x in box))
    at = lines.index(box[0])
    return lines[:at] + [warning] + [x for x in lines[at + 1:] if x not in box], warning


def _bulletin(doc: DocumentEntry, pages: list[list[Line]]) -> list[Section]:
    """`full` is the whole bulletin; `steps`, `parts`, `compliance` are parts of it."""
    lines = [x for page in _drop_repeated(pages) for x in page]
    if not lines:
        raise ParseError(f"{doc.doc_id}: no text")
    lines, warning = _precaution(lines)
    parts: dict[str, list[Line]] = {"steps": [], "parts": [], "compliance": []}
    current = None
    for line in lines:
        if line.text.startswith("Step 1."):
            current = "steps"
        elif line.text.startswith("Parts required"):
            current = "parts"
        elif line.text.upper().startswith("SERVICE BULLETIN COMPLIANCE"):
            current = "compliance"
        elif line.text.startswith(("Specific Torque", "SAFETY BULLETIN")):
            current = None
        elif (current == "steps" and parts["steps"] and line.page != parts["steps"][-1].page
              and not line.text.startswith("Step ")):
            current = None  # the next page starts with a figure
        if current:
            parts[current].append(line)
    if warning and parts["steps"]:  # the steps must not be read without it
        parts["steps"].insert(0, warning)
    titles = {"steps": "Procedure steps", "parts": "Parts required",
              "compliance": "Service bulletin compliance record"}
    sections = [_section("full", doc.title, lines)]
    for ref, chosen in parts.items():
        if chosen:
            section = _section(ref, titles[ref], chosen)
            sections.append(replace(section, text=f"{doc.title} - {titles[ref]}\n{section.text}"))
    return sections


def parse(doc: DocumentEntry) -> list[Section]:
    try:
        with pdfplumber.open(doc.path) as pdf:
            pages = [_page_lines(page, n) for n, page in enumerate(pdf.pages, 1)]
    except Exception as exc:  # pdfminer raises many types; one bad file must not stop the run
        raise ParseError(f"{doc.doc_id}: the file cannot be read ({type(exc).__name__})") from exc
    return {"manual": _manual, "sop": _sop, "bulletin": _bulletin}[doc.doc_type](doc, pages)
