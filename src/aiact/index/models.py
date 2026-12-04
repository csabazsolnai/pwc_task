"""Embedding and reranking models, loaded once per process."""

from functools import lru_cache

import numpy as np

from aiact.config import get_settings


@lru_cache
def _embedder():
    from sentence_transformers import SentenceTransformer

    s = get_settings()
    model = SentenceTransformer(s.embedding_model, revision=s.embedding_revision, device=s.device)
    model.max_seq_length = 1024  # chunks are at most ~650 tokens; queries are short
    return model


@lru_cache
def _reranker():
    from sentence_transformers import CrossEncoder

    s = get_settings()
    return CrossEncoder(
        s.reranker_model, revision=s.reranker_revision, device=s.device, max_length=1024
    )


def embed(texts: list[str], batch_size: int = 16) -> np.ndarray:
    """L2-normalised dense embeddings (bge-m3 needs no query instruction)."""
    return _embedder().encode(
        texts, batch_size=batch_size, normalize_embeddings=True, convert_to_numpy=True
    )


def rerank(query: str, passages: list[str]) -> list[float]:
    """Relevance score in [0, 1] for each passage."""
    if not passages:
        return []
    scores = _reranker().predict([(query, p) for p in passages], convert_to_numpy=True)
    return [float(x) for x in scores]
