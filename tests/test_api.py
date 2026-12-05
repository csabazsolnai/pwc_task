"""The API's contract with its clients (the UI), with the real agent graph.

Only the LLM and the search are faked, so the graph, its routing, the token streaming from
inside the synthesize node and the NDJSON encoding are the real ones. No GPU, database or
server needed.
"""

import json

import pytest
from fastapi.testclient import TestClient

from aiact.agent.graph import build_agent_graph
from aiact.agent.schemas import Analysis
from aiact.api import main
from aiact.llm import TextResult
from aiact.rag.evidence import Passage

ARTICLE_3 = Passage(
    "Article 3", "article", "3", "Definitions", None, False, ["Article 3(1)"],
    "(1) 'AI system' means a machine-based system ...",
)  # fmt: skip


class FakeLLM:
    """Triage says "simple"; each answer is streamed in word-sized tokens."""

    def __init__(self, answers: list[str], intent: str = "simple", fail: bool = False):
        self.answers, self.intent, self.fail = list(answers), intent, fail

    def structured(self, system, user, schema, **_):
        assert schema is Analysis, schema
        profile = {"role": "unknown", "system_description": None,
                   "annual_turnover_eur": None, "is_sme": None}  # fmt: skip
        value = Analysis.model_validate(
            {"intent": self.intent, "language": "en", "profile": profile}
        )
        return type("Result", (), {"value": value})

    def complete_stream(self, system, user, on_token, max_tokens=1200):
        if self.fail:
            raise RuntimeError("vLLM timed out")
        text = self.answers.pop(0)
        for i, word in enumerate(text.split(" ")):
            on_token(word if i == 0 else " " + word)
        return TextResult(text, 0.1, 100, len(text.split()), False, first_token_s=0.01)


class FakeRAG:
    """The RAG subgraph's output: one passage, judged sufficient."""

    def invoke(self, inputs):
        trace = [{"node": "retrieval", "ms": 1}]
        return {"evidence": [ARTICLE_3], "sufficient": True, "tried": [inputs["query"]],
                "trace": trace}  # fmt: skip


@pytest.fixture
def client(monkeypatch):
    def make(llm: FakeLLM) -> TestClient:
        graph = build_agent_graph(llm=llm, rag_graph=FakeRAG())
        monkeypatch.setattr(main, "graph", lambda: graph)
        return TestClient(main.app)  # not as a context manager: skips the startup warm-up

    return make


def _events(response) -> list[dict]:
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in response.text.splitlines()]


GOOD = "An AI system is a machine-based system that infers how to generate outputs [1]."


def test_stream_sends_steps_then_tokens_then_the_final_result(client):
    events = _events(
        client(FakeLLM([GOOD])).post("/ask/stream", json={"question": "What is an AI system?"})
    )
    kinds = [e["type"] for e in events]
    assert kinds[-1] == "final" and kinds.count("final") == 1
    assert "error" not in kinds
    steps = [e["node"] for e in events if e["type"] == "step"]
    assert steps == ["analyze", "execute", "synthesize", "verify"]
    # the tokens come between answer_start and the synthesize step, and add up to the answer
    start, done = (
        kinds.index("answer_start"),
        events.index(next(e for e in events if e.get("node") == "synthesize")),
    )
    assert set(kinds[start + 1 : done]) == {"token"}
    assert "".join(e["text"] for e in events if e["type"] == "token") == GOOD
    final = events[-1]
    assert final["answer"].startswith(GOOD) and "[1] Article 3 — Definitions" in final["answer"]
    assert final["verdict"]["ok"] is True
    assert [p["ref"] for p in final["evidence"]] == ["Article 3"]


def test_final_event_has_the_same_fields_as_ask(client):
    c = client(FakeLLM([GOOD, GOOD]))
    final = _events(c.post("/ask/stream", json={"question": "What is an AI system?"}))[-1]
    plain = c.post("/ask", json={"question": "What is an AI system?"}).json()
    assert set(final) - {"type"} == set(plain)
    assert final["answer"] == plain["answer"]


def test_a_rewrite_starts_a_second_answer(client):
    uncited = "An AI system is a machine-based system."  # no citation: the check fails
    events = _events(
        client(FakeLLM([uncited, GOOD])).post(
            "/ask/stream", json={"question": "What is an AI system?"}
        )
    )
    starts = [e["attempt"] for e in events if e["type"] == "answer_start"]
    assert starts == [1, 2]
    verdicts = [e["ok"] for e in events if e.get("node") == "verify"]
    assert verdicts == [False, True]
    assert events[-1]["answer"].startswith(GOOD)


def test_out_of_scope_answers_without_tokens(client):
    events = _events(
        client(FakeLLM([], intent="out_of_scope")).post(
            "/ask/stream", json={"question": "Is this GDPR compliant?"}
        )
    )
    assert [e["type"] for e in events] == ["step", "final"]
    assert "Artificial Intelligence Act" in events[-1]["answer"]


def test_a_failure_ends_the_stream_with_an_error_event(client):
    events = _events(
        client(FakeLLM([], fail=True)).post(
            "/ask/stream", json={"question": "What is an AI system?"}
        )
    )
    assert events[-1]["type"] == "error" and "vLLM timed out" in events[-1]["error"]
    assert "final" not in [e["type"] for e in events]


def test_invalid_questions_are_rejected(client):
    c = client(FakeLLM([]))
    assert c.post("/ask/stream", json={"question": "hi"}).status_code == 422
    assert c.post("/ask/stream", json={}).status_code == 422
