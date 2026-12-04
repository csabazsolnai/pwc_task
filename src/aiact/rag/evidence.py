"""Evidence passages: what the answering model reads ("read big").

Search returns chunks; the model gets the surrounding article, with the matched parts
marked, so that a paragraph like "1. Providers shall ..." is read in context. Articles
longer than `max_tokens` (e.g. Article 3, the definitions) are cut down to the matched
chunks and their neighbours.
"""

from dataclasses import dataclass, field
from typing import Literal

import psycopg

from aiact.corpus.chunk import approx_tokens
from aiact.index import store
from aiact.index.store import StoredChunk

MATCH_START, MATCH_END = "[MATCHED]", "[/MATCHED]"


@dataclass
class Passage:
    ref: str  # article or annex: "Article 26", "Annex III"
    kind: str
    number: str
    title: str
    chapter: str | None
    amended: bool  # any included part changed by Regulation (EU) 2026/1744
    matched: list[str]  # provisions that matched: "Article 26(7)"
    text: str
    source: Literal["search", "tool"] = "search"
    query: str = ""  # the search query or tool call that produced it
    complete: bool = True  # False if the article was cut down to fit
    score: float = 0.0

    @property
    def key(self) -> tuple[str, str]:
        return self.kind, self.number

    def to_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class _Piece:
    chunk: StoredChunk
    matched: bool
    text: str = field(default="")


def _chunk_text(chunk: StoredChunk, previous: StoredChunk | None) -> str:
    """A chunk's text; drops the opening line repeated across pieces of a split provision."""
    if previous is not None and chunk.points and previous.ref == chunk.ref:
        return "\n".join(chunk.text.splitlines()[1:])
    return chunk.text


def build_passage(
    conn: psycopg.Connection,
    hits: list[StoredChunk],
    max_tokens: int = 1500,
    source: Literal["search", "tool"] = "search",
    query: str = "",
    score: float = 0.0,
) -> Passage:
    """The article or annex containing `hits` (chunks of one article), matched parts marked."""
    first = hits[0]
    article = store.lookup(conn, first.kind, first.number)
    matched_ids = {h.id for h in hits}
    pieces, previous = [], None
    for c in article:
        pieces.append(_Piece(c, c.id in matched_ids, _chunk_text(c, previous)))
        previous = c

    complete = approx_tokens("\n".join(p.text for p in pieces)) <= max_tokens
    if not complete:
        # Keep matched chunks, then grow outwards with their neighbours while it fits.
        keep = {i for i, p in enumerate(pieces) if p.matched}
        budget = max_tokens - sum(approx_tokens(pieces[i].text) for i in keep)
        distance = 1
        while budget > 0 and distance < len(pieces):
            added = False
            for i in sorted(keep):
                for j in (i - distance, i + distance):
                    if 0 <= j < len(pieces) and j not in keep:
                        cost = approx_tokens(pieces[j].text)
                        if cost <= budget:
                            keep.add(j)
                            budget -= cost
                            added = True
            if not added:
                break
            distance += 1
        pieces = [p for i, p in enumerate(pieces) if i in keep]

    lines = []
    for p in pieces:
        lines.append(f"{MATCH_START}\n{p.text}\n{MATCH_END}" if p.matched else p.text)
    return Passage(
        ref=f"{'Article' if first.kind == 'article' else 'Annex'} {first.number}",
        kind=first.kind,
        number=first.number,
        title=first.title,
        chapter=first.chapter,
        amended=any(p.chunk.amended for p in pieces),
        matched=sorted({h.ref for h in hits}, key=lambda r: [h.ref for h in hits].index(r)),
        text="\n".join(lines),
        source=source,
        query=query,
        complete=complete,
        score=score,
    )


def format_for_prompt(passages: list[Passage]) -> str:
    """Evidence block for the answering model, with numbered sources."""
    blocks = []
    for i, p in enumerate(passages, 1):
        flags = []
        if p.amended:
            flags.append("amended by Regulation (EU) 2026/1744")
        if not p.complete:
            flags.append("excerpt")
        flag = f" ({'; '.join(flags)})" if flags else ""
        blocks.append(f"[{i}] {p.ref} — {p.title}{flag}\n{p.text}")
    return "\n\n".join(blocks)
