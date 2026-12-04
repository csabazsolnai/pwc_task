"""BM25 keyword search over the chunks, in memory.

Postgres full-text ranking (`ts_rank`) has no inverse document frequency: a match on
"AI" or "system", which occur in most chunks, counts as much as a match on a rare,
telling term. On the development set this made keyword search, and the hybrid built on
it, worse than dense search alone (see docs/decisions.md). BM25 weighs terms by rarity.

The corpus is ~740 chunks, so the index is built in memory at first use. Postgres still
does the linguistics: terms are the stemmed, stop-word-free lexemes of its `tsvector`
(the same `english` configuration for chunks and queries).
"""

import math
import re
from collections import Counter
from dataclasses import dataclass

import psycopg

from aiact.index import store
from aiact.index.store import StoredChunk

_LEXEME = re.compile(r"'((?:[^']|'')+)':([\d,A-D]+)")


def _terms(tsvector_text: str) -> Counter[str]:
    """Term frequencies from a tsvector's text form: 'word':1,5 'other':3."""
    tf: Counter[str] = Counter()
    for lexeme, positions in _LEXEME.findall(tsvector_text):
        tf[lexeme.replace("''", "'")] = len(positions.split(","))
    return tf


@dataclass
class BM25Index:
    chunks: list[StoredChunk]
    tfs: list[Counter[str]]
    idf: dict[str, float]
    avg_len: float
    k1: float = 1.2
    b: float = 0.75

    @classmethod
    def build(cls, conn: psycopg.Connection) -> "BM25Index":
        rows = conn.execute(f"SELECT {store.COLUMNS}, tsv::text FROM chunks ORDER BY position")
        chunks, tfs = [], []
        for row in rows.fetchall():
            chunks.append(StoredChunk(*row[:-1]))
            tfs.append(_terms(row[-1]))
        n = len(chunks)
        df: Counter[str] = Counter(term for tf in tfs for term in tf)
        idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        avg_len = sum(sum(tf.values()) for tf in tfs) / n
        return cls(chunks, tfs, idf, avg_len)

    def search(self, conn: psycopg.Connection, query: str, k: int) -> list[StoredChunk]:
        q = conn.execute("SELECT to_tsvector('english', %s)::text", (query,)).fetchone()[0]
        terms = [t for t in _terms(q) if t in self.idf]
        if not terms:
            return []
        scored = []
        for chunk, tf in zip(self.chunks, self.tfs, strict=True):
            length = sum(tf.values())
            score = 0.0
            for t in terms:
                f = tf.get(t, 0)
                if f:
                    norm = f + self.k1 * (1 - self.b + self.b * length / self.avg_len)
                    score += self.idf[t] * f * (self.k1 + 1) / norm
            if score > 0:
                scored.append((score, chunk.position, chunk))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [c for _, _, c in scored[:k]]


_index: tuple[str | None, BM25Index] | None = None


def get_index(conn: psycopg.Connection) -> BM25Index:
    """The index for the current database contents, rebuilt if the index fingerprint changed."""
    global _index
    fp = store.current_fingerprint(conn)
    if _index is None or _index[0] != fp:
        _index = (fp, BM25Index.build(conn))
    return _index[1]
