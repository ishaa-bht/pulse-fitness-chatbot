"""BM25 search over KB chunks.

BM25 scores a chunk higher when it contains more of the query's terms, when those terms are
rare across the KB, and when the chunk is not padded with unrelated text. Terms come from
retrieval.normalizer, so a Devanagari or romanized question can match an English chunk
through shared '@concept' terms.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from retrieval.chunker import Chunk, chunk_kb
from retrieval.normalizer import terms


@dataclass
class Hit:
    chunk: Chunk
    score: float


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1 = k1
        self.b = b
        self.term_counts = [Counter(terms(c.text)) for c in chunks]
        self.lengths = [sum(tc.values()) for tc in self.term_counts]
        self.avg_length = sum(self.lengths) / len(self.lengths)

        chunks_with_term = Counter()
        for tc in self.term_counts:
            chunks_with_term.update(tc.keys())
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - df + 0.5) / (df + 0.5)) for t, df in chunks_with_term.items()}

    def score(self, query_terms: list[str], i: int) -> float:
        tc = self.term_counts[i]
        length_factor = 1 - self.b + self.b * self.lengths[i] / self.avg_length
        total = 0.0
        for term in set(query_terms):
            freq = tc.get(term, 0)
            if freq:
                total += self.idf[term] * freq * (self.k1 + 1) / (freq + self.k1 * length_factor)
        return total

    def search(self, query: str, k: int = 4) -> list[Hit]:
        query_terms = terms(query)
        hits = [Hit(chunk, self.score(query_terms, i)) for i, chunk in enumerate(self.chunks)]
        hits = [h for h in hits if h.score > 0]
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]


def load_index(kb_dir: Path | None = None) -> BM25Index:
    kb_dir = kb_dir or Path(__file__).resolve().parent.parent / "kb"
    return BM25Index(chunk_kb(kb_dir))


if __name__ == "__main__":
    import sys

    index = load_index()
    question = " ".join(sys.argv[1:]) or "sauna thamel ma cha ki chhaina?"
    print(f"query: {question}\nterms: {terms(question)}\n")
    for hit in index.search(question):
        print(f"{hit.score:6.2f}  {hit.chunk.id:34s} {hit.chunk.heading}")
