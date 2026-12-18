from pathlib import Path

import pytest

from ingest.models import DocumentEntry
from ingest.parsers.pdf import ParseError, _cell, _clean, parse
from tests.pdfmaker import table, text, write_pdf


def doc(path: Path, doc_type: str) -> DocumentEntry:
    return DocumentEntry("DOC-1", str(path), doc_type, "Title", "x100", "engineer", "1", "h")


def footer(n):
    return [text("Made-up Manual Chapter 1", 30, 8), text(f"DOC-1 - {n} - Rev. A", 800, 7)]


def test_manual_sections_tables_and_noise(tmp_path):
    contents = [text(f"1.{n} Heading . . . . . . . . . . {n}", 100 + n * 20) for n in range(1, 4)]
    pages = [
        [text("Cover page", 100, 26, True)],
        contents,
        footer(1) + [
            text("Chapter 1 Safety", 60, 17, True),
            text("1.1 Lockout", 100, 13, True),
            text("Switch off the isolator.", 130),
            text("1.1.1 A sub-heading", 150, 11, True),
            table([["Part", "Number"], ["Belt", "X-1"]], 180),
            text("RESTRICTED", 400, 60, True, x=150, rotated=True),
        ],
        footer(2) + [
            text("WARNING: high voltage.", 100),
            text("1.2 A long heading that", 140, 13, True),
            text("wraps to a second line", 156, 13, True),
            text("Body of one two.", 180),
        ],
    ]
    sections = parse(doc(write_pdf(tmp_path / "m.pdf", pages), "manual"))
    by_ref = {s.section_ref: s for s in sections}
    assert list(by_ref) == ["0", "1.1", "1.2"]  # no Contents page, no empty chapter heading
    first = by_ref["1.1"]
    assert first.text.startswith("1.1 Lockout\nSwitch off the isolator.")
    assert "A sub-heading" in first.text and "Belt | X-1" in first.text
    assert (first.page_from, first.page_to) == (3, 4) and first.has_table and first.has_warning
    assert by_ref["1.2"].title == "A long heading that wraps to a second line"
    everything = " ".join(s.text for s in sections)
    assert "RESTRICTED" not in everything and "Rev. A" not in everything


def test_sop_sections(tmp_path):
    signed = text("APPROVED: SERVICE MANAGER", 770)  # a footer above the bottom margin
    pages = [[
        text("Document No. DOC-1", 80),
        text("1. SCOPE:", 120, 11, True),
        text("Applies to x100.", 140),
        text("1. Stop the machine.", 160),  # a numbered step, not a heading
        text("2. RECORDS:", 200, 11, True),
        signed,
    ], [
        text("Write it down.", 220),
        signed,
    ]]
    sections = parse(doc(write_pdf(tmp_path / "s.pdf", pages), "sop"))
    assert [(s.section_ref, s.title) for s in sections] == [
        ("0", "Front matter"), ("1", "Scope"), ("2", "Records")]
    assert "1. Stop the machine." in sections[1].text
    assert all("APPROVED" not in s.text for s in sections)


def test_bulletin_has_full_steps_parts_and_compliance(tmp_path):
    header = [text("Service Bulletin [1]", 60, 16, True)]
    pages = [
        header + [text("Reason: a fault.", 100), text("HIGH VOLTAGE. ISOLATE", 115, italic=True),
                  text("THE SYSTEM FIRST.", 130, italic=True), text("Step 1. Open the cover.", 150),
                  text("Step 2. Tighten.", 170)],
        header + [text("FIGURE labels", 120), text("Parts required:", 200, 10, True),
                  table([["Part No.", "Qty"], ["X-9", "1"]], 220)],
        header + [text("SAFETY BULLETIN", 120, 12, True), text("Be careful.", 140),
                  text("SERVICE BULLETIN COMPLIANCE RECORD", 200, 11, True),
                  text("Serial number", 220)],
    ]
    parts = {s.section_ref: s for s in parse(doc(write_pdf(tmp_path / "b.pdf", pages), "bulletin"))}
    assert list(parts) == ["full", "steps", "parts", "compliance"]
    warning = "⚠ HIGH VOLTAGE. ISOLATE THE SYSTEM FIRST."
    assert warning in parts["steps"].text and warning in parts["full"].text
    assert "Step 2. Tighten." in parts["steps"].text and "FIGURE" not in parts["steps"].text
    assert "X-9 | 1" in parts["parts"].text and "careful" not in parts["parts"].text
    assert "Serial number" in parts["compliance"].text
    assert all(x in parts["full"].text for x in ("Reason", "Step 1", "X-9", "careful"))
    assert "Service Bulletin [1]" not in parts["full"].text  # repeated on every page


@pytest.mark.parametrize(
    "doc_type, pages, message",
    [
        ("manual", [[]], "no text"),
        ("sop", [[], []], "no text"),
        ("bulletin", [[]], "no text"),
        ("manual", [[text("1.1 A", 100, 13, True), text("b", 120), text("1.1 A", 140, 13, True)]],
         "appears twice"),
    ],
)
def test_bad_documents(tmp_path, doc_type, pages, message):
    with pytest.raises(ParseError, match=message):
        parse(doc(write_pdf(tmp_path / "x.pdf", pages), doc_type))


@pytest.mark.parametrize("doc_type", ["manual", "sop"])
def test_a_pdf_in_another_layout_is_cut_by_page(tmp_path, doc_type):
    pages = [[text("Our own notes", 100, 14, True), text("Check the fan.", 130)],
             [text("WARNING: switch off first.", 100), text("Then open it.", 120)]]
    sections = parse(doc(write_pdf(tmp_path / "x.pdf", pages), doc_type))
    assert [s.section_ref for s in sections] == ["p1", "p2"]
    assert sections[0].text.splitlines()[0].endswith(", page 1")
    assert "Check the fan." in sections[0].text and sections[1].has_warning


def test_a_code_broken_by_a_table_cell_is_joined():
    assert _cell("DET_VIEW_1_AR\nM_NO_DATA") == "DET_VIEW_1_ARM_NO_DATA"
    assert _cell("Detector board\nand cable") == "Detector board and cable"
    assert _cell("see SET_A\nor the manual") == "see SET_A or the manual"


def test_an_unnamed_symbol_becomes_a_warning_sign():
    assert _clean("\x00 RESTRICTED: certified only") == "⚠ RESTRICTED: certified only"


def test_a_damaged_file(tmp_path):
    path = tmp_path / "damaged.pdf"
    path.write_bytes(b"%PDF-1.4 not really")
    with pytest.raises(ParseError, match="cannot be read"):
        parse(doc(path, "manual"))
