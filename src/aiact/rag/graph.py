"""The RAG subgraph: search the AI Act for one piece of information.

    START → prepare_query → retrieve → grade ─(sufficient, or out of attempts)→ expand → END
                 ▲                       │
                 └──────(weak results)───┘

- prepare_query: the first attempt uses the query as given; later attempts ask the LLM
  for a rewrite in the Act's own vocabulary, knowing what was tried and found.
- retrieve: hybrid search (exact article lookup + BM25 + dense, fused), one chunk per
  article, optionally reranked.
- grade: the LLM marks which results are relevant and whether they suffice
  (corrective RAG). Irrelevant results are dropped; relevant ones accumulate.
- expand: "read big": each relevant chunk becomes its surrounding article.

The subgraph has its own state. Its input is `query` and its output is `evidence`
plus a short trace; the main graph never sees candidates or intermediate queries.
"""

import operator
import time
from collections.abc import Callable
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from aiact.config import get_settings
from aiact.index import store
from aiact.llm import LLM, LLMOutputTruncated
from aiact.rag import retrieve
from aiact.rag.evidence import Passage, build_passage
from aiact.rag.prompts import (
    GRADE_SYSTEM,
    REWRITE_SYSTEM,
    Grade,
    Rewrite,
    grade_user_message,
    rewrite_user_message,
)
from aiact.rag.retrieve import Hit


def _merge_hits(old: list[Hit], new: list[Hit]) -> list[Hit]:
    """Reducer: accumulate relevant hits across attempts, one per article."""
    seen = {(h.chunk.kind, h.chunk.number) for h in old}
    return old + [h for h in new if (h.chunk.kind, h.chunk.number) not in seen]


class RagInput(TypedDict):
    query: str


class RagOutput(TypedDict):
    evidence: list[Passage]
    sufficient: bool
    tried: list[str]
    trace: list[dict]


class RagState(TypedDict, total=False):
    query: str  # the information needed (input)
    current_query: str  # the query of the current attempt
    tried: list[str]
    attempts: int
    candidates: list[Hit]  # results of the current attempt
    relevant: Annotated[list[Hit], _merge_hits]  # relevant results of all attempts
    sufficient: bool
    evidence: list[Passage]  # output
    trace: Annotated[list[dict], operator.add]  # what happened, for the UI


def build_rag_graph(llm: LLM | None = None, max_attempts: int | None = None):
    settings = get_settings()
    max_attempts = max_attempts or settings.rag_max_attempts
    llm_factory: Callable[[], LLM] = (lambda: llm) if llm else LLM

    def prepare_query(state: RagState) -> dict:
        tried = state.get("tried", [])
        if not tried:
            query = state["query"]
        else:
            seen = [f"{h.chunk.ref} ({h.chunk.title})" for h in state.get("candidates", [])]
            try:
                query = (
                    llm_factory()
                    .structured(
                        REWRITE_SYSTEM,
                        rewrite_user_message(state["query"], tried, seen),
                        Rewrite,
                        max_tokens=150,
                    )
                    .value.query
                )
            except LLMOutputTruncated:
                query = state["query"]
        return {
            "current_query": query,
            "tried": tried + [query],
            "trace": [{"step": "query", "query": query, "attempt": len(tried) + 1}],
        }

    def retrieve_node(state: RagState) -> dict:
        query = state["current_query"]
        with store.connect() as conn:
            if settings.retrieval_rerank:
                hits = retrieve.with_rerank(conn, query, settings.retrieval_k * 3)
                hits = retrieve.one_per_article(hits)[: settings.retrieval_k]
            else:
                hits = retrieve.hybrid(conn, query, settings.retrieval_k, distinct_articles=True)
        return {
            "candidates": hits,
            "attempts": state.get("attempts", 0) + 1,
            "trace": [{"step": "retrieve", "query": query, "found": [h.chunk.ref for h in hits]}],
        }

    def grade(state: RagState) -> dict:
        candidates = state["candidates"]
        if not candidates:
            return {"sufficient": False, "trace": [{"step": "grade", "relevant": []}]}
        if settings.rag_grader == "none":
            relevant, sufficient = candidates, True
        else:
            message = grade_user_message(
                state["query"], [(h.chunk.heading, h.chunk.text) for h in candidates]
            )
            try:
                result = llm_factory().structured(GRADE_SYSTEM, message, Grade, max_tokens=100)
                numbers = sorted({n for n in result.value.relevant if 1 <= n <= len(candidates)})
                relevant = [candidates[n - 1] for n in numbers]
                sufficient = result.value.sufficient and bool(relevant)
            except LLMOutputTruncated:
                relevant, sufficient = candidates, True  # fail open: keep the results
        return {
            "relevant": relevant,
            "sufficient": sufficient,
            "trace": [
                {
                    "step": "grade",
                    "relevant": [h.chunk.ref for h in relevant],
                    "sufficient": sufficient,
                }
            ],
        }

    def route_after_grade(state: RagState) -> str:
        if state.get("sufficient") or state.get("attempts", 0) >= max_attempts:
            return "expand"
        return "prepare_query"

    def expand(state: RagState) -> dict:
        # Nothing judged relevant after all attempts: return the last results, so the
        # answering model can say what was found, but mark the search as insufficient.
        hits = state.get("relevant") or state.get("candidates", [])
        by_article: dict[tuple[str, str], list[Hit]] = {}
        for h in hits:
            by_article.setdefault((h.chunk.kind, h.chunk.number), []).append(h)
        with store.connect() as conn:
            evidence = [
                build_passage(
                    conn,
                    [h.chunk for h in group],
                    source="search",
                    query=state["query"],
                    score=group[0].score,
                )
                for group in by_article.values()
            ]
        return {
            "evidence": evidence,
            "sufficient": bool(state.get("sufficient")),
            "trace": [{"step": "expand", "passages": [p.ref for p in evidence]}],
        }

    def timed(fn: Callable) -> Callable:
        """Add the node's duration to its trace entry (for the load test)."""

        def wrapper(state: RagState) -> dict:
            start = time.perf_counter()
            update = fn(state)
            ms = round((time.perf_counter() - start) * 1000)
            update["trace"] = [entry | {"ms": ms} for entry in update.get("trace", [])]
            return update

        return wrapper

    graph = StateGraph(RagState, input_schema=RagInput, output_schema=RagOutput)
    graph.add_node("prepare_query", timed(prepare_query))
    graph.add_node("retrieve", timed(retrieve_node))
    graph.add_node("grade", timed(grade))
    graph.add_node("expand", timed(expand))
    graph.add_edge(START, "prepare_query")
    graph.add_edge("prepare_query", "retrieve")
    graph.add_edge("retrieve", "grade")
    graph.add_conditional_edges("grade", route_after_grade, ["prepare_query", "expand"])
    graph.add_edge("expand", END)
    return graph.compile(name="rag")
