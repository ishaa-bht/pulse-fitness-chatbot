from pathlib import Path

from retrieval.chunker import (HEADING, MIN_TAIL_CHARS, chunk_document, chunk_kb, split_blocks,
                               split_sections, split_table)

KB_DIR = Path(__file__).resolve().parent.parent / "kb"
CHUNKS = chunk_kb(KB_DIR)


def test_no_text_is_lost():
    """Every non-empty line of every KB doc appears in at least one chunk."""
    for path in KB_DIR.glob("*.md"):
        doc_chunks = "\n".join(c.text for c in CHUNKS if c.doc == path.name)
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                assert line.strip() in doc_chunks, f"{path.name}: lost line {line!r}"


def test_every_chunk_starts_with_its_headings():
    for c in CHUNKS:
        first_line = c.text.splitlines()[0]
        assert HEADING.match(first_line), c.id


def test_chunk_size_limit():
    # max_chars, plus the small tail that is allowed to join the last chunk
    assert all(len(c.text) <= 800 + MIN_TAIL_CHARS for c in CHUNKS)


def test_nepali_docs_are_tagged():
    assert {c.lang for c in CHUNKS if c.doc.endswith("-ne.md")} == {"ne"}
    assert {c.lang for c in CHUNKS if not c.doc.endswith("-ne.md")} == {"en"}


def test_chunk_ids_are_unique():
    assert len({c.id for c in CHUNKS}) == len(CHUNKS)


def test_sections_follow_heading_levels():
    md = "# Hours\n\n## Thamel\nOpen 5-21\n\n### Holidays\nClosed on Dashain\n\n## Baluwatar\nOpen 6-20\n"
    paths = [p for p, _ in split_sections(md)]
    assert paths == [["# Hours", "## Thamel"], ["# Hours", "## Thamel", "### Holidays"], ["# Hours", "## Baluwatar"]]


def test_table_is_one_block_even_without_blank_lines():
    body = "Prices below.\n| a | b |\n|---|---|\n| 1 | 2 |\nAfter the table."
    assert split_blocks(body) == ["Prices below.", "| a | b |\n|---|---|\n| 1 | 2 |", "After the table."]


def test_long_table_split_keeps_header_on_every_piece():
    table = "| item | price |\n|---|---|\n" + "\n".join(f"| thing {i} | {i}00 |" for i in range(40))
    pieces = split_table(table, max_chars=200)
    assert len(pieces) > 1
    for p in pieces:
        assert p.startswith("| item | price |\n|---|---|")
    rows = [r for p in pieces for r in p.splitlines()[2:]]
    assert len(rows) == 40                                       # every row kept, none twice


def test_long_section_overlaps_between_chunks():
    paragraphs = [f"Paragraph {i}. " + "word " * 30 for i in range(6)]
    md = "# Policy\n\n" + "\n\n".join(paragraphs)
    chunks = chunk_document("x.md", md, max_chars=400, overlap_chars=200)
    assert len(chunks) > 1
    for a, b in zip(chunks, chunks[1:]):
        last_block_of_a = a.text.split("\n\n")[-1]
        assert last_block_of_a in b.text                         # context carries over


def test_short_note_stays_with_its_table():
    discounts = next(c for c in CHUNKS if "| Student" in c.text)
    assert "Discounts do not stack" in discounts.text
