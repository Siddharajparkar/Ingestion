from ingest.chunking import chunk_document, split_section
from ingest.config import Config
from ingest.models import DocumentEntry, Section

DOC = DocumentEntry("DOC-1", "x.pdf", "manual", "Made-up Manual", "x100", "restricted", "1", "h")
SIZE = 400  # characters
SMALL = Config(chunk_size_tokens=SIZE // 4)
CONTEXT = "[Made-up Manual (x100) | 2.1 Things]"


def section(*lines: str, ref: str = "2.1") -> Section:
    return Section(ref, "Things", 1, 1, "\n".join([f"{ref} Things", *lines]))


def cut(*lines: str) -> list[str]:
    return split_section(DOC, section(*lines), SMALL)


def sentences(n: int) -> list[str]:
    return [f"Sentence number {i:02} says one thing." for i in range(n)]


def test_a_short_section_is_one_chunk_with_its_context():
    assert cut("Switch it off.") == [f"{CONTEXT}\nSwitch it off."]


def test_long_text_is_cut_into_whole_lines_that_overlap():
    pieces = cut(*sentences(40))
    assert len(pieces) > 2
    assert all(len(p) <= SIZE and p.startswith(CONTEXT) for p in pieces)
    bodies = [p.split("\n")[1:] for p in pieces]
    for before, after in zip(bodies, bodies[1:], strict=False):
        assert after[0] == before[-1]  # the overlap is a whole line
    assert set(sentences(40)) == {line for body in bodies for line in body}


def test_a_wrapped_step_is_never_cut():
    lines = []
    for i in range(1, 12):
        lines += [f"{i}. Turn the knob of unit {i} slowly until the green", f"light {i} stays on."]
    for piece in cut(*lines):
        body = piece.split("\n")[1:]
        assert body[0].endswith("until the green") and body[-1].endswith("stays on.")


def fault(code: str) -> list[str]:
    return [f"Error {code} — it broke", "Severity | Major", f"Cure {code}: replace part {code}."]


def test_one_fault_record_per_chunk():
    pieces = cut("These are the faults.", *fault("E1"), *fault("E2"))
    assert len(pieces) == 2  # both would fit in one chunk, but they are different faults
    assert "These are the faults." in pieces[0] and "E2" not in pieces[0]
    assert "E1" not in pieces[1] and "Cure E2" in pieces[1]


def test_a_long_fault_record_repeats_its_title():
    pieces = cut("Error E9 — it broke", *sentences(30))
    assert len(pieces) > 1 and all("Error E9 — it broke" in p for p in pieces)
    assert all(len(p) <= SIZE for p in pieces)


def test_a_split_table_repeats_its_first_row():
    rows = [f"C{i:02} | something happens here" for i in range(40)]
    rows.insert(20, "Code | Meaning")  # printed again where the page breaks
    pieces = cut("Code | Meaning", *rows)
    assert len(pieces) > 1
    assert all(p.split("\n")[1] == "Code | Meaning" for p in pieces)
    assert all(len(p) <= SIZE for p in pieces)


def test_every_piece_carries_the_warning():
    warning = "⚠ DANGER: stored charge can kill. Earth it first."
    pieces = cut(*sentences(10), warning, *sentences(20)[10:])
    assert len(pieces) > 1 and all(warning in p for p in pieces)
    assert all(len(p) <= SIZE for p in pieces)


def test_one_huge_line_is_cut_between_words():
    words = [f"w{i}" for i in range(500)]
    pieces = cut(" ".join(words))
    assert all(len(p) <= SIZE for p in pieces)
    assert set(words) == {w for p in pieces for w in p.split("\n", 1)[1].split()}


def test_ids_are_stable_and_never_cross_sections():
    sections = [section("First. " * 3, ref="2.1"), section(*sentences(30), ref="2.2")]
    chunks, empty = chunk_document(DOC, sections, SMALL)
    assert empty == [] and chunks == chunk_document(DOC, sections, SMALL)[0]
    assert [c.chunk_id for c in chunks][:2] == ["DOC-1:2.1:0", "DOC-1:2.2:0"]
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert all("First." not in c.text for c in chunks if c.section_ref == "2.2")
    assert all((c.acl_role, c.product_id) == ("restricted", "x100") for c in chunks)


def test_an_empty_section_gives_no_chunk_and_is_reported():
    assert chunk_document(DOC, [section()], SMALL) == ([], ["2.1"])
