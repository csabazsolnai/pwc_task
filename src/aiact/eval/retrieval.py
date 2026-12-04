"""Retriever evaluation: does search return the provisions it is responsible for?

Scored against each question's `retrieval` labels: the provisions a search should find.
Fines (Articles 99, 101) and application dates (Article 113) are excluded from these
labels, because the agent gets them from the `calculate_fine` and `get_deadline` tools.
Questions without retrieval labels are skipped.

Two query modes keep the retriever's score independent of other components:
- `question`: the question text as the query (a fixed baseline);
- `planner`: the search queries the planner wrote for the question, from a committed
  snapshot (eval/queries/planner_<set>.json). The snapshot is only regenerated on
  request, so a planner change cannot silently change the retrieval score.

Matching is at article/annex level: a chunk of Article 26(7) counts for "Article 26".
"""

import hashlib
import json
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from aiact.config import get_settings
from aiact.eval.dataset import EVAL_DIR, ArticleKey, Question, parse_ref
from aiact.index.store import StoredChunk
from aiact.rag import retrieve
from aiact.rag.retrieve import Hit

K = 5

Method = Callable[[psycopg.Connection, str, int], list[Hit]]


def _hits(chunks) -> list[Hit]:
    return [Hit(c, 0.0) for c in chunks]


METHODS: dict[str, Method] = {
    "keyword (ts_rank)": lambda conn, q, k: _hits(retrieve.keyword_ts_rank(conn, q, k)),
    "keyword (BM25)": lambda conn, q, k: _hits(retrieve.keyword(conn, q, k)),
    "dense": lambda conn, q, k: _hits(retrieve.dense(conn, q, k)),
    "hybrid": lambda conn, q, k: retrieve.hybrid(conn, q, k),
    "hybrid, 1 chunk/article": lambda conn, q, k: retrieve.hybrid(
        conn, q, k, distinct_articles=True
    ),
}


def _subgraph_method() -> Method:
    """The full RAG subgraph (search, LLM grading, rewrite on weak results)."""
    from aiact.rag.graph import build_rag_graph

    graph = build_rag_graph()

    def run_subgraph(conn, query, k):
        out = graph.invoke({"query": query})
        return [
            Hit(
                StoredChunk(
                    p.ref,
                    0,
                    p.ref,
                    p.kind,
                    p.number,
                    None,
                    None,
                    p.title,
                    None,
                    p.amended,
                    p.ref,
                    "",
                ),
                p.score,
            )  # fmt: skip
            for p in out["evidence"]
        ][:k]

    return run_subgraph


RERANK_METHOD: dict[str, Method] = {
    "hybrid + rerank": lambda conn, q, k: retrieve.with_rerank(conn, q, k),
}


# --- planner query snapshots ---


def _prompt_fingerprint() -> str:
    from aiact.agent.prompts import ANALYZE_SYSTEM, PLAN_SYSTEM

    return hashlib.sha256((ANALYZE_SYSTEM + PLAN_SYSTEM).encode()).hexdigest()[:12]


def snapshot_path(set_name: str) -> Path:
    return EVAL_DIR / "queries" / f"planner_{set_name}.json"


def generate_planner_queries(questions: list[Question]) -> dict:
    """Run triage and planning on each question; keep the plan's search queries."""
    from aiact.agent.prompts import ANALYZE_SYSTEM, PLAN_SYSTEM, plan_user_message
    from aiact.agent.schemas import Analysis, Plan
    from aiact.llm import LLM, LLMOutputTruncated

    llm = LLM()
    queries: dict[str, list[str]] = {}
    notes: dict[str, str] = {}
    for q in questions:
        try:
            analysis = llm.structured(ANALYZE_SYSTEM, q.text, Analysis).value
            plan = llm.structured(
                PLAN_SYSTEM, plan_user_message(q.text, analysis.profile.model_dump_json()), Plan
            ).value
            queries[q.id] = [s.query for s in plan.steps if s.tool == "rag_search"]
            if not queries[q.id]:
                notes[q.id] = "plan had no rag_search step"
        except LLMOutputTruncated as error:
            queries[q.id], notes[q.id] = [], f"planning failed: {error}"
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": get_settings().llm_served_name,
        "prompts": _prompt_fingerprint(),
        "queries": queries,
        "notes": notes,
    }


def load_or_generate(set_name: str, questions: list[Question], regenerate: bool) -> dict:
    path = snapshot_path(set_name)
    snapshot = json.loads(path.read_text()) if path.exists() and not regenerate else None
    if snapshot is None:
        snapshot = generate_planner_queries(questions)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n")
    return snapshot


# --- scoring ---


@dataclass
class Score:
    hit: float  # any expected provision in the top K
    recall: float  # share of expected provisions in the top K
    recall10: float  # same, top 10 (question mode only)
    rr: float  # reciprocal rank of the first expected provision (question mode only)
    found: list[str] = field(default_factory=list)


def _key(hit: Hit) -> ArticleKey:
    return hit.chunk.kind, hit.chunk.number


def score_question_mode(hits: list[Hit], expected: set[ArticleKey]) -> Score:
    keys = [_key(h) for h in hits]
    first = next((i for i, key in enumerate(keys, 1) if key in expected), None)
    top5, top10 = set(keys[:K]), set(keys[:10])
    return Score(
        hit=float(bool(top5 & expected)),
        recall=len(top5 & expected) / len(expected),
        recall10=len(top10 & expected) / len(expected),
        rr=1.0 / first if first else 0.0,
        found=[h.chunk.ref for h in hits[:K]],
    )


def score_planner_mode(per_query: list[list[Hit]], expected: set[ArticleKey]) -> Score:
    """Union of each query's top K, as the agent would collect evidence."""
    found = {_key(h) for hits in per_query for h in hits[:K]}
    return Score(
        hit=float(bool(found & expected)),
        recall=len(found & expected) / len(expected),
        recall10=float("nan"),
        rr=float("nan"),
        found=sorted({h.chunk.ref for hits in per_query for h in hits[:K]}),
    )


@dataclass
class Result:
    set_name: str
    questions: list[Question]
    methods: list[str]
    question_mode: dict[str, dict[str, Score]]  # method -> question id -> score
    planner_mode: dict[str, dict[str, Score]]
    latency_ms: dict[str, float]
    snapshot: dict


def run(
    set_name: str,
    questions: list[Question],
    rerank: bool,
    regenerate: bool,
    subgraph: bool = False,
) -> Result:
    questions = [q for q in questions if q.expected.retrieval]
    methods = METHODS | (RERANK_METHOD if rerank else {})
    if subgraph:
        methods = methods | {"RAG subgraph (graded, rewrites)": _subgraph_method()}
    # The retrieval set already consists of search queries; planner mode applies to the
    # question sets only.
    snapshot = (
        load_or_generate(set_name, questions, regenerate)
        if set_name != "retrieval"
        else {"generated_at": "-", "model": "-", "prompts": "-", "queries": {}, "notes": {}}
    )
    qmode: dict[str, dict[str, Score]] = {m: {} for m in methods}
    pmode: dict[str, dict[str, Score]] = {m: {} for m in methods}
    latencies: dict[str, list[float]] = {m: [] for m in methods}

    from aiact.index import store

    with store.connect() as conn:
        for method in methods.values():  # load models and indexes before timing
            method(conn, "warm-up", 1)
        for q in questions:
            expected = {parse_ref(r) for r in q.expected.retrieval}
            for name, method in methods.items():
                start = time.perf_counter()
                hits = method(conn, q.text, 10)
                latencies[name].append(time.perf_counter() - start)
                qmode[name][q.id] = score_question_mode(hits, expected)
                queries = snapshot["queries"].get(q.id) or []
                pmode[name][q.id] = score_planner_mode(
                    [method(conn, query, K) for query in queries], expected
                )
    return Result(
        set_name=set_name,
        questions=questions,
        methods=list(methods),
        question_mode=qmode,
        planner_mode=pmode,
        latency_ms={m: statistics.median(v) * 1000 for m, v in latencies.items()},
        snapshot=snapshot,
    )


# --- report ---


def _mean(scores: dict[str, Score], attr: str) -> float:
    return statistics.mean(getattr(s, attr) for s in scores.values())


def report(result: Result) -> str:
    snap = result.snapshot
    planner = bool(snap["queries"])  # the retrieval set has no planner queries
    best = "hybrid, 1 chunk/article"
    head = "| Method | Question as query: hit@5 | recall@5 | recall@10 | MRR@10 |"
    head += " Planner queries: recall@5 |" if planner else ""
    lines = [
        f"# Retriever evaluation: {result.set_name} set",
        "",
        f"{len(result.questions)} queries with retrieval labels. Provisions supplied by tools "
        "(fines: Articles 99, 101; dates: Article 113) are not counted. Matching at "
        f"article/annex level; top {K} results per query.",
        "",
        head + " Latency per query |",
        "|---" * (7 if planner else 6) + "|",
    ]
    for m in result.methods:
        q, p = result.question_mode[m], result.planner_mode[m]
        row = (
            f"| {m} | {_mean(q, 'hit'):.2f} | {_mean(q, 'recall'):.2f} | "
            f"{_mean(q, 'recall10'):.2f} | {_mean(q, 'rr'):.2f} |"
        )
        row += f" {_mean(p, 'recall'):.2f} |" if planner else ""
        lines.append(row + f" {result.latency_ms[m]:.0f} ms |")
    if planner:
        n_queries = [len(snap["queries"].get(q.id) or []) for q in result.questions]
        lines += [
            "",
            f"Planner queries: snapshot `{snapshot_path(result.set_name)}` generated "
            f"{snap['generated_at']} with {snap['model']} (prompts {snap['prompts']}); "
            f"{statistics.mean(n_queries):.1f} queries per question.",
        ]
        if snap["prompts"] != _prompt_fingerprint():
            lines.append(
                "**The prompts have changed since this snapshot; regenerate it to measure the "
                "current planner.**"
            )
    lines += ["", f"## Per query ({best})", ""]
    if planner:
        lines += [
            "| Question | Search must find | Question as query | Planner queries "
            "| Planner's queries |",
            "|---|---|---|---|---|",
        ]
    else:
        lines += ["| Query | Search must find | recall@5 | Top 5 |", "|---|---|---|---|"]
    for q in result.questions:
        qs, ps = result.question_mode[best][q.id], result.planner_mode[best][q.id]
        if planner:
            queries = snap["queries"].get(q.id) or []
            note = snap.get("notes", {}).get(q.id)
            shown = "<br>".join(queries) if queries else f"_{note or 'none'}_"
            lines.append(
                f"| {q.id} | {', '.join(q.expected.retrieval)} | {qs.recall:.2f} | "
                f"{ps.recall:.2f} | {shown} |"
            )
        else:
            lines.append(
                f"| {q.id}: {q.text} | {', '.join(q.expected.retrieval)} | {qs.recall:.2f} | "
                f"{', '.join(qs.found)} |"
            )
    return "\n".join(lines) + "\n"


def to_json(result: Result) -> dict:
    return {
        "set": result.set_name,
        "k": K,
        "snapshot": {k: v for k, v in result.snapshot.items() if k != "queries"},
        "methods": {
            m: {
                "question_mode": {
                    "hit@5": _mean(result.question_mode[m], "hit"),
                    "recall@5": _mean(result.question_mode[m], "recall"),
                    "recall@10": _mean(result.question_mode[m], "recall10"),
                    "mrr@10": _mean(result.question_mode[m], "rr"),
                },
                "planner_mode": {"recall@5": _mean(result.planner_mode[m], "recall")},
                "latency_ms": result.latency_ms[m],
                "per_question": {
                    qid: {
                        "question_mode_recall@5": result.question_mode[m][qid].recall,
                        "planner_mode_recall@5": result.planner_mode[m][qid].recall,
                        "found": result.question_mode[m][qid].found,
                    }
                    for qid in result.question_mode[m]
                },
            }
            for m in result.methods
        },
    }
