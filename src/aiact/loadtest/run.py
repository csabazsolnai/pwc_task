"""Load test: many questions against the HTTP API, at several concurrency levels.

For each level, N questions are sent with at most C in flight. Recorded per request:
end-to-end latency, the server's per-node timings (from the trace), and the number of LLM
calls. In parallel, vLLM's Prometheus metrics are sampled every second (requests running
and waiting, KV-cache use, token counters), to see whether the LLM server is the
bottleneck.

Questions come from the evaluation sets (development, test and retrieval queries), so
the mix covers out-of-scope, simple and complex questions; the order is shuffled with a
fixed seed.
"""

import asyncio
import random
import re
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass, field

import httpx

from aiact.eval.dataset import load_set


def question_pool(seed: int) -> list[str]:
    pool = []
    for name in ("dev", "test", "retrieval"):
        pool += [q.text for q in load_set(name)[1]]
    random.Random(seed).shuffle(pool)
    return pool


@dataclass
class RequestResult:
    latency_s: float
    ok: bool
    intent: str = ""
    node_ms: dict[str, float] = field(default_factory=dict)
    llm_calls: int = 0
    error: str = ""


def _breakdown(trace: list[dict]) -> tuple[dict[str, float], int]:
    """Milliseconds per component, and LLM calls, from the agent's trace."""
    ms: dict[str, float] = defaultdict(float)
    calls = 0
    for entry in trace:
        node = entry["node"]
        if node == "execute":
            tool = entry.get("tool", "")
            if tool == "rag_search":
                for step in entry.get("steps", []):
                    name = {"query": "search: rewrite", "retrieve": "search: retrieval"}.get(
                        step["step"], f"search: {step['step']}"
                    )
                    ms[name] += step.get("ms", 0)
                    if step["step"] == "grade" or (
                        step["step"] == "query" and step.get("attempt", 1) > 1
                    ):
                        calls += 1
            else:
                ms[f"tool: {tool}"] += entry["ms"]
                calls += tool == "classify_risk"
        else:
            ms[node] += entry["ms"]
            calls += node in ("analyze", "plan", "synthesize", "verify")
    return dict(ms), calls


async def _ask(client: httpx.AsyncClient, url: str, question: str) -> RequestResult:
    start = time.perf_counter()
    try:
        response = await client.post(f"{url}/ask", json={"question": question})
        latency = time.perf_counter() - start
        if response.status_code != 200:
            return RequestResult(latency, False, error=f"HTTP {response.status_code}")
        body = response.json()
        ms, calls = _breakdown(body["trace"])
        return RequestResult(latency, True, body["intent"], ms, calls)
    except httpx.HTTPError as error:
        return RequestResult(time.perf_counter() - start, False, error=type(error).__name__)


_METRIC = re.compile(r"^(vllm:[a-z_]+)(?:\{[^}]*\})? ([0-9.e+-]+)$", re.M)


async def _sample_vllm(vllm_url: str, samples: list[dict], stop: asyncio.Event) -> None:
    async with httpx.AsyncClient(timeout=5) as client:
        while not stop.is_set():
            try:
                text = (await client.get(f"{vllm_url}/metrics")).text
                values: dict[str, float] = defaultdict(float)
                for name, value in _METRIC.findall(text):
                    values[name] += float(value)
                samples.append({"t": time.perf_counter(), **values})
            except httpx.HTTPError:
                pass
            try:
                await asyncio.wait_for(stop.wait(), timeout=1.0)
            except TimeoutError:
                pass


@dataclass
class LevelResult:
    concurrency: int
    results: list[RequestResult]
    wall_s: float
    vllm: list[dict]


async def run_level(
    url: str, vllm_url: str, questions: list[str], concurrency: int, timeout_s: float
) -> LevelResult:
    semaphore = asyncio.Semaphore(concurrency)
    samples: list[dict] = []
    stop = asyncio.Event()
    sampler = asyncio.create_task(_sample_vllm(vllm_url, samples, stop))
    limits = httpx.Limits(max_connections=concurrency)
    async with httpx.AsyncClient(timeout=timeout_s, limits=limits) as client:

        async def one(q: str) -> RequestResult:
            async with semaphore:
                return await _ask(client, url, q)

        start = time.perf_counter()
        results = await asyncio.gather(*(one(q) for q in questions))
        wall = time.perf_counter() - start
    stop.set()
    await sampler
    return LevelResult(concurrency, list(results), wall, samples)


def _pct(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    values = sorted(values)
    return values[min(len(values) - 1, round(p / 100 * (len(values) - 1)))]


def summarize(level: LevelResult) -> dict:
    ok = [r for r in level.results if r.ok]
    lat = [r.latency_s for r in ok]
    nodes: dict[str, list[float]] = defaultdict(list)
    for r in ok:
        for name, ms in r.node_ms.items():
            nodes[name].append(ms)
    total_node_ms = sum(sum(v) for v in nodes.values()) or 1
    vllm = level.vllm

    def series(name: str) -> list[float]:
        return [s.get(name, 0.0) for s in vllm]

    tokens = (
        (series("vllm:generation_tokens_total")[-1] - series("vllm:generation_tokens_total")[0])
        if len(vllm) > 1
        else 0.0
    )
    duration = (vllm[-1]["t"] - vllm[0]["t"]) if len(vllm) > 1 else level.wall_s
    by_intent: dict[str, list[float]] = defaultdict(list)
    for r in ok:
        by_intent[r.intent].append(r.latency_s)
    kv = series("vllm:kv_cache_usage_perc") or series("vllm:gpu_cache_usage_perc")
    return {
        "concurrency": level.concurrency,
        "requests": len(level.results),
        "errors": len(level.results) - len(ok),
        "wall_s": level.wall_s,
        "throughput_per_min": len(ok) / level.wall_s * 60,
        "latency_s": {
            "mean": statistics.mean(lat) if lat else float("nan"),
            "p50": _pct(lat, 50),
            "p90": _pct(lat, 90),
            "p95": _pct(lat, 95),
            "p99": _pct(lat, 99),
            "max": max(lat, default=float("nan")),
        },
        "latency_by_intent_p50_s": {k: _pct(v, 50) for k, v in by_intent.items()},
        "requests_by_intent": {k: len(v) for k, v in by_intent.items()},
        "llm_calls_mean": statistics.mean(r.llm_calls for r in ok) if ok else 0,
        "node_ms_mean": {
            k: sum(v) / len(ok) for k, v in sorted(nodes.items(), key=lambda kv: -sum(kv[1]))
        },
        "node_share": {k: sum(v) / total_node_ms for k, v in nodes.items()},
        "vllm": {
            "running_mean": statistics.mean(series("vllm:num_requests_running") or [0]),
            "running_max": max(series("vllm:num_requests_running") or [0]),
            "waiting_max": max(series("vllm:num_requests_waiting") or [0]),
            "kv_cache_max": max(kv or [0]),
            "generation_tokens_per_s": tokens / duration if duration else 0.0,
        },
        "errors_detail": [r.error for r in level.results if not r.ok][:5],
    }


def report(summaries: list[dict], meta: dict) -> str:
    lines = [
        "# Load test",
        "",
        f"{meta['description']}",
        "",
        "| Concurrency | Requests | Errors | p50 | p90 | p95 | p99 | Max | Throughput "
        "| LLM calls / request | vLLM running (mean / max) | vLLM waiting (max) "
        "| KV cache (max) | Generated tokens/s |",
        "|---" * 14 + "|",
    ]
    for s in summaries:
        lat, v = s["latency_s"], s["vllm"]
        lines.append(
            f"| {s['concurrency']} | {s['requests']} | {s['errors']} | {lat['p50']:.1f} s | "
            f"{lat['p90']:.1f} s | {lat['p95']:.1f} s | {lat['p99']:.1f} s | {lat['max']:.1f} s | "
            f"{s['throughput_per_min']:.1f}/min | {s['llm_calls_mean']:.1f} | "
            f"{v['running_mean']:.1f} / {v['running_max']:.0f} | {v['waiting_max']:.0f} | "
            f"{v['kv_cache_max']:.0%} | {v['generation_tokens_per_s']:.0f} |"
        )
    lines += ["", "## Where the time goes (mean per request, ms)", ""]
    names = sorted(
        {n for s in summaries for n in s["node_ms_mean"]},
        key=lambda n: -summaries[0]["node_ms_mean"].get(n, 0),
    )
    lines.append("| Component | " + " | ".join(f"c={s['concurrency']}" for s in summaries) + " |")
    lines.append("|---" * (len(summaries) + 1) + "|")
    for n in names:
        cells = [
            f"{s['node_ms_mean'].get(n, 0):,.0f} ({s['node_share'].get(n, 0):.0%})"
            for s in summaries
        ]
        lines.append(f"| {n} | " + " | ".join(cells) + " |")
    lines += ["", "## Median latency by route", ""]
    lines.append("| Route | " + " | ".join(f"c={s['concurrency']}" for s in summaries) + " |")
    lines.append("|---" * (len(summaries) + 1) + "|")
    for intent in ("out_of_scope", "simple", "complex"):
        cells = [
            f"{s['latency_by_intent_p50_s'].get(intent, float('nan')):.1f} s "
            f"(n={s['requests_by_intent'].get(intent, 0)})"
            for s in summaries
        ]
        lines.append(f"| {intent} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"
