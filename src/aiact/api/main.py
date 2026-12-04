"""HTTP API around the agent graph.

    POST /ask     {"question": "..."} -> answer, route, verdict, evidence and timed trace
    GET  /health  readiness: database index and LLM server reachable

The graph is compiled once at startup. Endpoints are synchronous: FastAPI runs them in a
thread pool, so concurrent requests run the graph in parallel and vLLM batches their
LLM calls.
"""

import time
from functools import lru_cache

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from aiact.agent.graph import build_agent_graph, final_answer
from aiact.config import get_settings
from aiact.index import store

# FastAPI's built-in OpenTelemetry instrumentation is off: we do not export telemetry, and
# FastAPI 0.165 calls a logging API that opentelemetry-api 1.46 changed (TypeError on every
# request). Per-node timings are in the response trace instead.
app = FastAPI(
    title="EU AI Act assistant",
    version="0.1.0",
    telemetry={"tracing": False, "metrics": False, "logs": False},
)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


class AskResponse(BaseModel):
    answer: str
    intent: str
    language: str
    verdict: dict | None
    plan: list[dict]
    evidence: list[dict]
    trace: list[dict]
    total_ms: int


@lru_cache
def graph():
    return build_agent_graph()


def run(question: str) -> AskResponse:
    start = time.perf_counter()
    state = graph().invoke({"question": question})
    return AskResponse(
        answer=final_answer(state),
        intent=state.get("intent", ""),
        language=state.get("language", "en"),
        verdict=state.get("verdict"),
        plan=[s.model_dump() for s in state.get("plan", [])],
        evidence=[
            {
                "ref": p.ref,
                "title": p.title,
                "matched": p.matched,
                "amended": p.amended,
                "source": p.source,
                "query": p.query,
                "text": p.text,
            }
            for p in state.get("evidence", [])
        ],
        trace=state.get("trace", []),
        total_ms=round((time.perf_counter() - start) * 1000),
    )


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest) -> AskResponse:
    return run(request.question)


@app.get("/health")
def health() -> dict:
    try:
        with store.connect() as conn:
            chunks = store.count(conn)
        llm_url = get_settings().llm_base_url.removesuffix("/v1")
        httpx.get(f"{llm_url}/health", timeout=5).raise_for_status()
    except Exception as error:  # report any dependency failure as not ready
        raise HTTPException(status_code=503, detail=str(error)) from error
    return {"status": "ok", "chunks": chunks}


@app.on_event("startup")
def warm_up() -> None:
    """Build the graph and load the embedding model before the first request."""
    from aiact.index.models import embed

    graph()
    embed(["warm-up"])
