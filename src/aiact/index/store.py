"""Postgres store: chunk metadata, keyword index and vectors in one table.

- `embedding`: pgvector column with an HNSW index (cosine distance) for dense search.
- `tsv`: generated full-text column with a GIN index for keyword search. Postgres ranks
  with `ts_rank`, which is similar to but not the same as BM25.
- `kind`, `number`, `part`: ordinary columns, for exact lookup of "Article 6(3)".
"""

import hashlib
import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

from aiact.config import get_settings
from aiact.corpus.chunk import Chunk

log = logging.getLogger(__name__)

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS chunks (
    id         text PRIMARY KEY,
    position   integer NOT NULL,
    ref        text NOT NULL,
    kind       text NOT NULL,
    number     text NOT NULL,
    part       text,
    points     text,
    title      text NOT NULL,
    chapter    text,
    amended    boolean NOT NULL,
    heading    text NOT NULL,
    text       text NOT NULL,
    questions  text NOT NULL DEFAULT '',  -- generated questions; indexed, never shown
    embedding  vector({dim}) NOT NULL,
    tsv        tsvector GENERATED ALWAYS AS (
                   to_tsvector('english', heading || ' ' || coalesce(chapter, '') || ' ' || text
                                          || ' ' || questions)) STORED
);
CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_ref_idx ON chunks (kind, number, part);

CREATE TABLE IF NOT EXISTS index_meta (
    key   text PRIMARY KEY,
    value text NOT NULL
);
"""

COLUMNS = "id, position, ref, kind, number, part, points, title, chapter, amended, heading, text"


@dataclass
class StoredChunk:
    id: str
    position: int
    ref: str
    kind: str
    number: str
    part: str | None
    points: str | None
    title: str
    chapter: str | None
    amended: bool
    heading: str
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


@contextmanager
def connect() -> Iterator[psycopg.Connection]:
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        register_vector(conn)
        yield conn


def index_text(chunk: Chunk, questions: list[str]) -> str:
    """Text that is embedded: the chunk with its context, plus its generated questions."""
    if not questions:
        return chunk.embedding_text
    return chunk.embedding_text + "\nQuestions this answers:\n" + "\n".join(questions)


def fingerprint(corpus_sha: str, chunks: list[Chunk], questions: dict[str, list[str]]) -> str:
    """Identifies an index build: corpus version, embedding model, chunks and questions."""
    s = get_settings()
    payload = {
        "corpus": corpus_sha,
        "model": f"{s.embedding_model}@{s.embedding_revision}",
        "chunks": hashlib.sha256(
            json.dumps([index_text(c, questions.get(c.id, [])) for c in chunks]).encode()
        ).hexdigest(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def current_fingerprint(conn: psycopg.Connection) -> str | None:
    if not conn.execute("SELECT to_regclass('index_meta')").fetchone()[0]:
        return None
    row = conn.execute("SELECT value FROM index_meta WHERE key = 'fingerprint'").fetchone()
    return row[0] if row else None


def rebuild(
    conn: psycopg.Connection,
    chunks: list[Chunk],
    questions: dict[str, list[str]],
    vectors: np.ndarray,
    fp: str,
) -> None:
    """Replace the index contents in one transaction."""
    dim = get_settings().embedding_dim
    with conn.transaction():
        conn.execute("DROP TABLE IF EXISTS chunks")
        conn.execute(SCHEMA.format(dim=dim))
        with conn.cursor() as cur:
            cur.executemany(
                f"INSERT INTO chunks ({COLUMNS}, questions, embedding) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (
                        c.id,
                        c.position,
                        c.ref,
                        c.kind,
                        c.number,
                        c.part,
                        c.points,
                        c.title,
                        c.chapter,
                        c.amended,
                        c.heading,
                        c.text,
                        "\n".join(questions.get(c.id, [])),
                        vec,
                    )
                    for c, vec in zip(chunks, vectors, strict=True)
                ],
            )
        conn.execute(
            "INSERT INTO index_meta (key, value) VALUES ('fingerprint', %s) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
            (fp,),
        )
    log.info("indexed %d chunks", len(chunks))


def _rows(cur) -> list[StoredChunk]:
    return [StoredChunk(*row) for row in cur.fetchall()]


def dense_search(conn: psycopg.Connection, vector: np.ndarray, k: int) -> list[StoredChunk]:
    cur = conn.execute(
        f"SELECT {COLUMNS} FROM chunks ORDER BY embedding <=> %s LIMIT %s", (vector, k)
    )
    return _rows(cur)


def keyword_search(conn: psycopg.Connection, query: str, k: int) -> list[StoredChunk]:
    """Full-text search with OR semantics: a chunk matches if it shares any query term.

    `plainto_tsquery` joins terms with AND, which finds nothing for long questions, so
    its output is rewritten to OR; ranking then favours chunks matching more terms.
    """
    cur = conn.execute(
        f"""
        WITH q AS (
            SELECT to_tsquery('english',
                   replace(plainto_tsquery('english', %s)::text, '&', '|')) AS query
        )
        SELECT {COLUMNS} FROM chunks, q
        WHERE q.query::text <> '' AND tsv @@ q.query
        ORDER BY ts_rank(tsv, q.query) DESC, position
        LIMIT %s
        """,
        (query, k),
    )
    return _rows(cur)


def lookup(
    conn: psycopg.Connection, kind: str, number: str, part: str | None = None
) -> list[StoredChunk]:
    """All chunks of one article/annex, or of one paragraph/point, in document order."""
    if part:
        cur = conn.execute(
            f"SELECT {COLUMNS} FROM chunks WHERE kind = %s AND number = %s AND part = %s "
            "ORDER BY position",
            (kind, number, part),
        )
    else:
        cur = conn.execute(
            f"SELECT {COLUMNS} FROM chunks WHERE kind = %s AND number = %s ORDER BY position",
            (kind, number),
        )
    return _rows(cur)


def count(conn: psycopg.Connection) -> int:
    return conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
