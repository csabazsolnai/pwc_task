"""State of the main agent graph.

One shared state per question. Each node returns only the fields it changes; fields
with a reducer (Annotated[..., fn]) are merged instead of replaced.
"""

import operator
from typing import Annotated, TypedDict

from aiact.agent.schemas import Profile, Step
from aiact.rag.evidence import Passage
from aiact.tools.base import ToolResult


def merge_evidence(old: list[Passage], new: list[Passage]) -> list[Passage]:
    """Reducer: add passages, one per article/annex; repeated hits extend `matched`."""
    merged = list(old)
    index = {p.key: i for i, p in enumerate(merged)}
    for p in new:
        if p.key in index:
            existing = merged[index[p.key]]
            extra = [m for m in p.matched if m not in existing.matched]
            if extra:
                existing.matched = existing.matched + extra
        else:
            index[p.key] = len(merged)
            merged.append(p)
    return merged


class AgentInput(TypedDict):
    question: str


class AgentState(TypedDict, total=False):
    question: str
    # analyze
    intent: str  # out_of_scope | simple | complex
    language: str
    profile: Profile
    # plan / execute
    plan: list[Step]
    step: int  # index of the next step to execute
    results: Annotated[list[ToolResult], operator.add]
    evidence: Annotated[list[Passage], merge_evidence]
    # synthesize / verify
    answer: str
    verdict: dict  # {"ok": bool, "problems": [...], "missing": [...]}
    retries: int
    feedback: str  # verifier's problems, for a rewrite
    # what happened, with timings: for the UI, evaluation and load test
    trace: Annotated[list[dict], operator.add]
