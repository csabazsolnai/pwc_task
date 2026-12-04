"""Generated questions per chunk ("doc2query"), to bridge user and legal vocabulary.

Users ask "Can individuals complain to an authority?"; the act says "Right to lodge a
complaint with a market surveillance authority". At ingestion, the LLM writes a few
everyday-language questions that each chunk answers; they are indexed with the chunk
(dense and BM25) but never shown to the answering model.

The questions are cached in a committed JSON file, keyed by chunk id and a hash of the
chunk text, so ingestion is reproducible without the LLM and only changed chunks are
regenerated. The evaluation queries were written independently, before generation.
"""

import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field

from aiact.corpus.chunk import Chunk

log = logging.getLogger(__name__)

CACHE = Path("data/generated/chunk_questions.json")

SYSTEM = """\
You help index the EU AI Act for search. Given one passage, write 3 short questions that \
a compliance officer or product manager, who is not a lawyer, might ask and that this \
passage answers. Use everyday wording, not the passage's legal terms, and make each \
question different. Do not mention article numbers."""


class GeneratedQuestions(BaseModel):
    questions: list[Annotated[str, Field(max_length=160)]] = Field(min_length=1, max_length=3)


def text_hash(chunk: Chunk) -> str:
    return hashlib.sha256(chunk.embedding_text.encode()).hexdigest()[:16]


def load_cache(path: Path = CACHE) -> dict[str, dict]:
    return json.loads(path.read_text()) if path.exists() else {}


def generate(chunks: list[Chunk], path: Path = CACHE, workers: int = 16) -> dict[str, dict]:
    """Generate questions for chunks missing from the cache (or changed); returns the cache."""
    from aiact.llm import LLM, LLMOutputTruncated

    cache = load_cache(path)
    todo = [c for c in chunks if cache.get(c.id, {}).get("hash") != text_hash(c)]
    log.info("generating questions for %d of %d chunks", len(todo), len(chunks))
    llm = LLM()

    def one(chunk: Chunk) -> tuple[str, dict]:
        try:
            result = llm.structured(
                SYSTEM, chunk.embedding_text, GeneratedQuestions, max_tokens=300
            )
            questions = [" ".join(q.split()) for q in result.value.questions]
        except LLMOutputTruncated:
            questions = []
        return chunk.id, {"hash": text_hash(chunk), "questions": questions}

    with ThreadPoolExecutor(workers) as pool:  # vLLM batches concurrent requests
        for i, (cid, entry) in enumerate(pool.map(one, todo), 1):
            cache[cid] = entry
            if i % 100 == 0:
                log.info("%d/%d", i, len(todo))

    current = {c.id for c in chunks}
    cache = {k: v for k, v in sorted(cache.items()) if k in current}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, indent=1, ensure_ascii=False) + "\n")
    return cache


def questions_for(chunks: list[Chunk], cache: dict[str, dict]) -> dict[str, list[str]]:
    """Cached questions for each chunk; empty if missing or stale."""
    out = {}
    for c in chunks:
        entry = cache.get(c.id)
        out[c.id] = entry["questions"] if entry and entry["hash"] == text_hash(c) else []
    return out
