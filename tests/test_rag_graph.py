"""The RAG subgraph's control flow, with a scripted LLM and fake search (no DB, no GPU)."""

from contextlib import contextmanager
from dataclasses import dataclass

import pytest

from aiact.index.store import StoredChunk
from aiact.rag import graph as rag_graph
from aiact.rag.evidence import Passage
from aiact.rag.prompts import Grade, Rewrite
from aiact.rag.retrieve import Hit


def _chunk(number: str) -> StoredChunk:
    ref = f"Article {number}"
    return StoredChunk(ref, 0, ref, "article", number, None, None, "", None, False, ref, "text")


@dataclass
class _Result:
    value: object


class ScriptedLLM:
    """Returns the next scripted answer for each schema, and records the calls."""

    def __init__(self, grades: list[Grade], rewrites: list[str] = ()):
        self.grades, self.rewrites, self.calls = list(grades), list(rewrites), []

    def structured(self, system, user, schema, **_):
        self.calls.append(schema.__name__)
        if schema is Grade:
            return _Result(self.grades.pop(0))
        if schema is Rewrite:
            return _Result(Rewrite(query=self.rewrites.pop(0)))
        raise AssertionError(schema)


@pytest.fixture
def fake_search(monkeypatch):
    """Search returns Articles 1-2 for the first query and Article 3 for any other."""
    results = {"first query": [_chunk("1"), _chunk("2")]}

    def hybrid(conn, query, k, distinct_articles=False):
        return [Hit(c, 1.0) for c in results.get(query, [_chunk("3")])]

    @contextmanager
    def connect():
        yield None

    def build_passage(conn, chunks, **kwargs):
        c = chunks[0]
        return Passage(c.ref, c.kind, c.number, "", None, False, [c.ref], "text", **kwargs)

    monkeypatch.setattr(rag_graph.retrieve, "hybrid", hybrid)
    monkeypatch.setattr(rag_graph.store, "connect", connect)
    monkeypatch.setattr(rag_graph, "build_passage", build_passage)


def test_sufficient_results_end_after_one_search(fake_search):
    llm = ScriptedLLM([Grade(relevant=[2], sufficient=True)])
    out = rag_graph.build_rag_graph(llm).invoke({"query": "first query"})
    assert [p.ref for p in out["evidence"]] == ["Article 2"]  # Article 1 graded irrelevant
    assert out["tried"] == ["first query"]
    assert llm.calls == ["Grade"]


def test_weak_results_trigger_a_rewritten_query(fake_search):
    llm = ScriptedLLM(
        [Grade(relevant=[1], sufficient=False), Grade(relevant=[1], sufficient=True)],
        rewrites=["second query"],
    )
    out = rag_graph.build_rag_graph(llm).invoke({"query": "first query"})
    assert out["tried"] == ["first query", "second query"]
    assert llm.calls == ["Grade", "Rewrite", "Grade"]
    # relevant results of both attempts are kept
    assert [p.ref for p in out["evidence"]] == ["Article 1", "Article 3"]
    assert out["sufficient"]


def test_stops_after_max_attempts(fake_search):
    llm = ScriptedLLM([Grade(relevant=[], sufficient=False)] * 2, rewrites=["second query"])
    out = rag_graph.build_rag_graph(llm, max_attempts=2).invoke({"query": "first query"})
    assert len(out["tried"]) == 2
    assert not out["sufficient"]
    # nothing relevant: the last results are returned, marked insufficient
    assert [p.ref for p in out["evidence"]] == ["Article 3"]
