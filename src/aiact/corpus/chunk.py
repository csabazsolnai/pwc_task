"""Turn parsed provisions into retrieval chunks, along the act's own structure.

Most provisions (a numbered paragraph, an annex point or section) become one chunk.
A provision longer than `max_tokens` is split at its top-level list items, for example
Article 3 into its definitions and Article 5(1) into the prohibited practices; the
provision's opening line ("1. The following AI practices shall be prohibited:") is
repeated in each piece so it reads on its own.

Chunks are what we embed and rerank ("search small"). At answer time, the agent reads
the surrounding article ("read big"), using `position` to find neighbours.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

from aiact.corpus.parse import Provision

# Top-level list item: "(a) ...", "(12) ...", "3. ...", "3.1. ...", "— ...".
_ITEM = re.compile(r"^(\([0-9a-z]+\)|\d+(?:\.\d+)*\.|—)\s")


def approx_tokens(text: str) -> int:
    """Rough token count (bge-m3 and Qwen average ~1.3 tokens per English word here)."""
    return round(len(text.split()) * 1.3)


@dataclass
class Chunk:
    id: str  # "Article 5(1)#2": provision reference and piece number
    position: int  # order in the act, for finding neighbours
    ref: str  # provision reference, e.g. "Article 5(1)"
    kind: str  # "article" or "annex"
    number: str  # "5", "III"
    part: str | None
    points: str | None  # "points (a)-(c)" when the provision was split
    title: str
    chapter: str | None
    amended: bool
    text: str

    @property
    def heading(self) -> str:
        where = f"{self.ref}, {self.points}" if self.points else self.ref
        return f"{where} — {self.title}" if self.title else where

    @property
    def embedding_text(self) -> str:
        """What gets embedded and keyword-indexed: heading and chapter/section give context.

        The chapter matters for retrieval: "is X allowed?" should land in Chapter II
        (prohibited practices), not in other provisions that merely mention X.
        """
        context = f"\n{self.chapter}" if self.chapter else ""
        return f"{self.heading}{context}\n{self.text}"


def _split_items(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Split into the opening line and top-level items (label, text incl. nested lines)."""
    lines = text.splitlines()
    lead, items = lines[0], []
    for line in lines[1:]:
        m = _ITEM.match(line)  # indented lines never match: nested items stay with their parent
        if m:
            items.append((m.group(1), line))
        elif items:
            items[-1] = (items[-1][0], items[-1][1] + "\n" + line)
        else:
            lead += "\n" + line
    return lead, items


def _points_label(labels: list[str]) -> str:
    labels = [label.rstrip(".") for label in labels]
    return f"point {labels[0]}" if len(labels) == 1 else f"points {labels[0]}–{labels[-1]}"


def chunk_provision(
    p: Provision, max_tokens: int, target_tokens: int, count: Callable[[str], int]
) -> list[tuple[str | None, str]]:
    """(points label, text) pieces of one provision.

    Provisions up to `max_tokens` stay whole. Longer ones are split into pieces of about
    `target_tokens`, so that e.g. each piece of Article 3 holds only a few definitions.
    """
    if count(p.text) <= max_tokens:
        return [(None, p.text)]
    lead, items = _split_items(p.text)
    if len(items) < 2:
        return [(None, p.text)]  # nothing to split on; keep it whole
    pieces: list[tuple[str | None, str]] = []
    labels: list[str] = []
    body: list[str] = []
    for label, item in items:
        candidate = "\n".join([lead, *body, item])
        if body and count(candidate) > target_tokens:
            pieces.append((_points_label(labels), "\n".join([lead, *body])))
            labels, body = [], []
        labels.append(label)
        body.append(item)
    pieces.append((_points_label(labels), "\n".join([lead, *body])))
    return pieces


def chunk(
    provisions: list[Provision],
    max_tokens: int = 400,
    target_tokens: int = 150,
    count: Callable[[str], int] = approx_tokens,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for p in provisions:
        pieces = chunk_provision(p, max_tokens, target_tokens, count)
        for i, (points, text) in enumerate(pieces, start=1):
            chunks.append(
                Chunk(
                    id=f"{p.ref}#{i}",
                    position=len(chunks),
                    ref=p.ref,
                    kind=p.kind,
                    number=p.number,
                    part=p.part,
                    points=points,
                    title=p.title,
                    chapter=p.chapter,
                    amended=p.amended,
                    text=text,
                )
            )
    return chunks
