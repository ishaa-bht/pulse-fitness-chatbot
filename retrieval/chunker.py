"""Split knowledge-base documents into chunks by Markdown heading.

Rules:
- A new section starts at every #, ## or ### heading.
- Every chunk starts with its heading path (e.g. "# Membership plans / ## Discounts"),
  so a chunk still makes sense on its own.
- Paragraphs, lists and tables are never cut in the middle.
- A section longer than max_chars is split between blocks. A table that is too long on
  its own is split between rows, and each piece repeats the table's header row.
- When a section is split, the last block of one chunk is repeated at the start of the
  next (if it is short), so the context carries over.
- A very short last piece is merged into the chunk before it instead of standing alone.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
MIN_TAIL_CHARS = 150


@dataclass
class Chunk:
    id: str
    doc: str
    lang: str
    heading: str
    text: str


def split_sections(markdown: str) -> list[tuple[list[str], str]]:
    """Return (heading_path, body) for every section that has a body."""
    sections = []
    path: list[str] = []
    body: list[str] = []

    def close_section():
        text = "\n".join(body).strip()
        if text:
            sections.append((list(path), text))

    for line in markdown.splitlines():
        match = HEADING.match(line)
        if match:
            close_section()
            body = []
            level = len(match.group(1))
            path = path[: level - 1] + [line.strip()]
        else:
            body.append(line)
    close_section()
    return sections


def split_blocks(body: str) -> list[str]:
    """Split a section body into blocks: paragraphs, lists and tables.

    Blocks are separated by blank lines. A table (lines starting with '|') is always its
    own block, even if there is no blank line around it.
    """
    blocks: list[str] = []
    current: list[str] = []
    in_table = False

    for line in body.splitlines():
        is_table_line = line.lstrip().startswith("|")
        if not line.strip() or is_table_line != in_table:
            if current:
                blocks.append("\n".join(current))
            current = []
        if line.strip():
            current.append(line)
        in_table = is_table_line
    if current:
        blocks.append("\n".join(current))
    return blocks


def split_table(table: str, max_chars: int) -> list[str]:
    """Split a long table between rows. Each piece keeps the header and separator rows."""
    lines = table.splitlines()
    header, rows = lines[:2], lines[2:]
    pieces, current = [], list(header)
    for row in rows:
        if len("\n".join(current + [row])) > max_chars and len(current) > 2:
            pieces.append("\n".join(current))
            current = list(header)
        current.append(row)
    pieces.append("\n".join(current))
    return pieces


def pack_blocks(blocks: list[str], max_chars: int, overlap_chars: int) -> list[str]:
    """Group blocks into pieces of at most max_chars, with a small overlap between pieces."""
    expanded = []
    for block in blocks:
        if block.startswith("|") and len(block) > max_chars:
            expanded.extend(split_table(block, max_chars))
        else:
            expanded.append(block)

    pieces: list[list[str]] = []
    current: list[str] = []
    for block in expanded:
        size = len("\n\n".join(current + [block]))
        if current and size > max_chars:
            pieces.append(current)
            last = current[-1]
            current = [last] if len(last) <= overlap_chars and not last.startswith("|") else []
        current.append(block)
    if current:
        pieces.append(current)

    if len(pieces) > 1 and len("\n\n".join(pieces[-1])) < MIN_TAIL_CHARS:
        tail = pieces.pop()
        pieces[-1] += [b for b in tail if b not in pieces[-1]]
    return ["\n\n".join(p) for p in pieces]


def chunk_document(name: str, markdown: str, max_chars: int = 800, overlap_chars: int = 200) -> list[Chunk]:
    lang = "ne" if name.endswith("-ne.md") else "en"
    chunks = []
    for path, body in split_sections(markdown):
        heading_lines = "\n".join(path)
        heading = " > ".join(HEADING.match(h).group(2) for h in path)
        budget = max(200, max_chars - len(heading_lines))
        for piece in pack_blocks(split_blocks(body), budget, overlap_chars):
            text = f"{heading_lines}\n\n{piece}" if heading_lines else piece
            chunks.append(Chunk(id=f"{name}#{len(chunks)}", doc=name, lang=lang, heading=heading, text=text))
    return chunks


def chunk_kb(kb_dir: Path, max_chars: int = 800, overlap_chars: int = 200) -> list[Chunk]:
    chunks = []
    for path in sorted(kb_dir.glob("*.md")):
        chunks.extend(chunk_document(path.name, path.read_text(encoding="utf-8"), max_chars, overlap_chars))
    return chunks


def save_chunks(chunks: list[Chunk], path: Path) -> None:
    """Write chunks to a JSON file, so they can be read without running the code."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [asdict(c) for c in chunks]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    all_chunks = chunk_kb(root / "kb")
    out_path = root / "results" / "chunks.json"
    save_chunks(all_chunks, out_path)

    sizes = [len(c.text) for c in all_chunks]
    print(f"{len(all_chunks)} chunks from 25 docs, size min {min(sizes)} / avg {sum(sizes) // len(sizes)} / max {max(sizes)} chars\n")
    for c in all_chunks:
        print(f"{c.id:34s} {c.lang}  {len(c.text):4d}  {c.heading}")
    print(f"\nWrote {out_path.relative_to(root)}")
