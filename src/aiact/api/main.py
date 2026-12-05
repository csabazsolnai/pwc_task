"""HTTP API around the agent graph.

    POST /ask         {"question": "..."} -> answer, route, verdict, evidence and timed trace
    POST /ask/stream  the same, streamed as NDJSON: steps as they finish, answer tokens
    GET  /health  readiness: database index and LLM server reachable

The graph is compiled once at startup. Endpoints are synchronous: FastAPI runs them in a
thread pool, so concurrent requests run the graph in parallel and vLLM batches their
LLM calls.
"""

import json
import time
from collections.abc import Iterator
from contextlib import asynccontextmanager
from functools import lru_cache

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from aiact.agent.graph import build_agent_graph, final_answer
from aiact.config import get_settings
from aiact.index import store

# FastAPI's built-in OpenTelemetry instrumentation is off: we do not export telemetry, and
# FastAPI 0.165 calls a logging API that opentelemetry-api 1.46 changed (TypeError on every
# request). Per-node timings are in the response trace instead.


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Build the graph and load the embedding model before the first request."""
    from aiact.index.models import embed

    graph()
    embed(["warm-up"])
    yield


app = FastAPI(
    title="EU AI Act assistant",
    version="0.1.0",
    telemetry={"tracing": False, "metrics": False, "logs": False},
    lifespan=lifespan,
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
    tools: list[dict]
    trace: list[dict]
    total_ms: int


@lru_cache
def graph():
    return build_agent_graph()


def to_response(state: dict, total_ms: int) -> AskResponse:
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
                "complete": p.complete,
                "text": p.text,
            }
            for p in state.get("evidence", [])
        ],
        tools=[
            {"tool": r.tool, "args": r.args, "summary": r.summary, "error": r.error}
            for r in state.get("results", [])
            if r.tool != "rag_search"
        ],
        trace=state.get("trace", []),
        total_ms=total_ms,
    )


def run(question: str) -> AskResponse:
    start = time.perf_counter()
    state = graph().invoke({"question": question})
    return to_response(state, round((time.perf_counter() - start) * 1000))


def stream_events(question: str) -> Iterator[str]:
    """Newline-delimited JSON events while the graph runs.

    {"type": "step", ...}          a node finished (its trace entry: node, ms, details)
    {"type": "answer_start", ...}  the answer is being (re)written: clear the shown text
    {"type": "token", "text": ...} a piece of the answer
    {"type": "final", ...}         the full result, as returned by POST /ask
    {"type": "error", ...}         the run failed
    """
    start = time.perf_counter()
    state: dict = {}
    try:
        for mode, chunk in graph().stream(
            {"question": question}, stream_mode=["updates", "custom", "values"]
        ):
            if mode == "values":
                state = chunk
            elif mode == "custom":
                yield json.dumps(chunk, ensure_ascii=False) + "\n"
            else:  # updates: one entry per finished node
                for change in chunk.values():
                    for entry in (change or {}).get("trace", []):
                        event = {"type": "step"} | entry
                        yield json.dumps(event, ensure_ascii=False, default=str) + "\n"
        final = to_response(state, round((time.perf_counter() - start) * 1000))
        yield json.dumps({"type": "final"} | final.model_dump(), ensure_ascii=False, default=str)
        yield "\n"
    except Exception as error:  # report to the client instead of cutting the stream
        yield json.dumps({"type": "error", "error": repr(error)}) + "\n"


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest) -> AskResponse:
    return run(request.question)


@app.post("/ask/stream")
def ask_stream(request: AskRequest) -> StreamingResponse:
    """The same as /ask, streamed: steps as they finish, then the answer token by token."""
    return StreamingResponse(stream_events(request.question), media_type="application/x-ndjson")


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
