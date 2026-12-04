"""Retrieval primitives: exact lookup, keyword, dense, fusion and reranking.

These are plain functions; the RAG subgraph decides when to call which.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

import psycopg

from aiact.index import bm25, store
from aiact.index.models import embed, rerank
from aiact.index.store import StoredChunk

# "Article 6", "Article 6(3)", "Art. 99(6a)", "Annex III"
_ARTICLE_REF = re.compile(r"\bArt(?:icle|\.)?\s*(\d+[a-z]?)(?:\s*\((\d+[a-z]?)\))?", re.I)
_ANNEX_REF = re.compile(r"\bAnnex\s+([IVXL]+)\b")

RRF_K = 60  # standard constant in reciprocal rank fusion


@dataclass
class Hit:
    chunk: StoredChunk
    score: float
    sources: list[str] = field(default_factory=list)  # which methods found it
    rerank_score: float | None = None


def explicit_refs(query: str) -> list[tuple[str, str, str | None]]:
    """(kind, number, paragraph) for every article or annex named in the query."""
    refs: list[tuple[str, str, str | None]] = []
    for m in _ARTICLE_REF.finditer(query):
        refs.append(("article", m.group(1).lower(), m.group(2)))
    for m in _ANNEX_REF.finditer(query):
        refs.append(("annex", m.group(1), None))
    return refs


def exact(conn: psycopg.Connection, query: str, k: int) -> list[StoredChunk]:
    """Chunks of the provisions named in the query, e.g. 'What does Article 6(3) say?'."""
    found: list[StoredChunk] = []
    for kind, number, part in explicit_refs(query):
        chunks = store.lookup(conn, kind, number, part) or store.lookup(conn, kind, number)
        found += [c for c in chunks if c.id not in {f.id for f in found}]
    return found[:k]


def keyword(conn: psycopg.Connection, query: str, k: int) -> list[StoredChunk]:
    """BM25 over Postgres lexemes (see aiact.index.bm25)."""
    return bm25.get_index(conn).search(conn, query, k)


def keyword_ts_rank(conn: psycopg.Connection, query: str, k: int) -> list[StoredChunk]:
    """Postgres ts_rank; kept for comparison, it ignores term rarity."""
    return store.keyword_search(conn, query, k)


def dense(conn: psycopg.Connection, query: str, k: int) -> list[StoredChunk]:
    return store.dense_search(conn, embed([query])[0], k)


def rrf(rankings: dict[str, list[StoredChunk]], k: int) -> list[Hit]:
    """Reciprocal rank fusion: score = sum over lists of 1 / (RRF_K + rank).

    Uses ranks only, because keyword and vector scores are on different scales.
    """
    hits: dict[str, Hit] = {}
    for source, ranking in rankings.items():
        for rank, chunk in enumerate(ranking, start=1):
            hit = hits.setdefault(chunk.id, Hit(chunk, 0.0))
            hit.score += 1.0 / (RRF_K + rank)
            hit.sources.append(source)
    return sorted(hits.values(), key=lambda h: -h.score)[:k]


def one_per_article(hits: list[Hit]) -> list[Hit]:
    """Keep the best-ranked chunk of each article or annex.

    The agent reads the whole surrounding article anyway, so further chunks of the same
    article only take slots from other provisions (dev set: 4 of 5 slots were Article
    5(1) for one query; recall 0.71 -> 0.74 with this).
    """
    seen: set[tuple[str, str]] = set()
    out = []
    for hit in hits:
        key = (hit.chunk.kind, hit.chunk.number)
        if key not in seen:
            seen.add(key)
            out.append(hit)
    return out


def hybrid(
    conn: psycopg.Connection,
    query: str,
    k: int,
    candidates: int = 20,
    distinct_articles: bool = False,
) -> list[Hit]:
    """Exact lookup, keyword and dense search, fused. Explicitly named provisions come first."""
    named = exact(conn, query, candidates)
    fused = rrf(
        {"keyword": keyword(conn, query, candidates), "dense": dense(conn, query, candidates)},
        2 * candidates,
    )
    named_ids = {c.id for c in named}
    hits = [Hit(c, 1.0, ["exact"]) for c in named]
    hits += [h for h in fused if h.chunk.id not in named_ids]
    if distinct_articles:
        hits = one_per_article(hits)
    return hits[:k]


def with_rerank(
    conn: psycopg.Connection,
    query: str,
    k: int,
    candidates: int = 20,
    first_stage: Callable[..., list[Hit]] = hybrid,
) -> list[Hit]:
    """Rerank the first stage's candidates with the cross-encoder; keep exact matches first."""
    hits = first_stage(conn, query, candidates)
    scores = rerank(query, [f"{h.chunk.heading}\n{h.chunk.text}" for h in hits])
    for hit, score in zip(hits, scores, strict=True):
        hit.rerank_score = score
    exact_hits = [h for h in hits if "exact" in h.sources]
    others = sorted((h for h in hits if "exact" not in h.sources), key=lambda h: -h.rerank_score)
    return (exact_hits + others)[:k]
