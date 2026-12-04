"""What every tool returns, and how tools fetch the provisions they rely on."""

from dataclasses import dataclass, field

from aiact.index import store
from aiact.rag.evidence import Passage, build_passage


@dataclass
class ToolResult:
    tool: str
    args: dict
    summary: str  # what the answering model reads
    data: dict = field(default_factory=dict)  # structured result, for the UI and evaluation
    evidence: list[Passage] = field(default_factory=list)  # source provisions, by reference
    error: str | None = None

    def to_dict(self) -> dict:
        d = dict(self.__dict__)
        d["evidence"] = [p.to_dict() for p in self.evidence]
        return d


def fetch_provisions(refs: list[tuple[str, str, list[str]]], query: str) -> list[Passage]:
    """Fetch provisions by reference (not by search), as evidence for a tool result.

    refs: (kind, number, parts), e.g. ("article", "99", ["4", "6"]); empty parts = whole.
    The named parts are marked as matched within their article.
    """
    passages = []
    with store.connect() as conn:
        for kind, number, parts in refs:
            chunks = store.lookup(conn, kind, number)
            matched = [c for c in chunks if not parts or c.part in parts] or chunks
            if matched:
                passages.append(build_passage(conn, matched, source="tool", query=query))
    return passages
