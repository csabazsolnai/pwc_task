"""Compare retrieval methods on an evaluation set's expected provisions.

Each question's text is used as the query, unchanged. In the full agent the planner
sends focused sub-queries instead, so multi-part questions score lower here than they
will in the agent; the comparison between methods is what matters.

Matching is at article/annex level: a chunk of Article 99(4) counts for "Article 99".

    python scripts/eval_retrieval.py [--set eval/dev_set.yaml] [--out report.md]
"""

import re
import statistics
import time
from collections.abc import Callable
from pathlib import Path

import click
import yaml

from aiact.index import store
from aiact.rag import retrieve
from aiact.rag.retrieve import Hit


def _as_hits(chunks) -> list[Hit]:
    return [Hit(c, 0.0) for c in chunks]


METHODS: dict[str, Callable] = {
    "keyword (ts_rank)": lambda conn, q, k: _as_hits(retrieve.keyword_ts_rank(conn, q, k)),
    "keyword (BM25)": lambda conn, q, k: _as_hits(retrieve.keyword(conn, q, k)),
    "dense": lambda conn, q, k: _as_hits(retrieve.dense(conn, q, k)),
    "hybrid": lambda conn, q, k: retrieve.hybrid(conn, q, k),
    "hybrid, 1 chunk/article": lambda conn, q, k: retrieve.hybrid(
        conn, q, k, distinct_articles=True
    ),
    "hybrid + rerank": lambda conn, q, k: retrieve.with_rerank(conn, q, k),
}


def parse_expected(ref: str) -> tuple[str, str]:
    """'Article 99' -> ('article', '99'); 'Annex III' -> ('annex', 'III')."""
    m = re.fullmatch(r"(Article|Annex)\s+(\w+)", ref.strip())
    if not m:
        raise ValueError(f"unexpected reference {ref!r}")
    return m.group(1).lower(), m.group(2)


def score(hits: list[Hit], expected: set[tuple[str, str]], k: int) -> dict[str, float]:
    found = [(h.chunk.kind, h.chunk.number) for h in hits]
    top = set(found[:k])
    first = next((i for i, f in enumerate(found, 1) if f in expected), None)
    return {
        "hit": float(bool(top & expected)),
        "recall": len(top & expected) / len(expected),
        "rr": 1.0 / first if first else 0.0,
    }


@click.command()
@click.option("--set", "set_path", type=click.Path(path_type=Path), default="eval/dev_set.yaml")
@click.option("--out", type=click.Path(path_type=Path))
@click.option("--details", is_flag=True, help="Print the top hits of each question.")
def main(set_path: Path, out: Path | None, details: bool) -> None:
    questions = [q for q in yaml.safe_load(set_path.read_text()) if q["expected"].get("articles")]
    results: dict[str, dict[str, list[float]]] = {m: {} for m in METHODS}
    per_question: dict[str, dict[str, tuple[float, float]]] = {}
    latencies: dict[str, list[float]] = {m: [] for m in METHODS}

    with store.connect() as conn:
        retrieve.dense(conn, "warm-up", 1)  # load the models before timing
        retrieve.with_rerank(conn, "warm-up", 1)
        for q in questions:
            expected = {parse_expected(r) for r in q["expected"]["articles"]}
            per_question[q["id"]] = {}
            for name, method in METHODS.items():
                start = time.perf_counter()
                hits = method(conn, q["question"], 10)
                latencies[name].append(time.perf_counter() - start)
                s5, s10 = score(hits, expected, 5), score(hits, expected, 10)
                for key, value in {
                    "hit@5": s5["hit"],
                    "recall@5": s5["recall"],
                    "recall@10": s10["recall"],
                    "MRR@10": s10["rr"],
                }.items():
                    results[name].setdefault(key, []).append(value)
                per_question[q["id"]][name] = (s5["recall"], s10["recall"])
                if details:
                    click.echo(f"{q['id']} {name}: " + ", ".join(h.chunk.ref for h in hits[:5]))

    metrics = ["hit@5", "recall@5", "recall@10", "MRR@10"]
    lines = [
        f"# Retrieval comparison ({set_path.name}, {len(questions)} questions)",
        "",
        "Query = the question text as written. Matching at article/annex level.",
        "",
        "| Method | " + " | ".join(metrics) + " | Median latency |",
        "|---" * (len(metrics) + 2) + "|",
    ]
    for name in METHODS:
        row = [f"{statistics.mean(results[name][m]):.2f}" for m in metrics]
        lat = statistics.median(latencies[name]) * 1000
        lines.append(f"| {name} | " + " | ".join(row) + f" | {lat:.0f} ms |")
    lines += [
        "",
        "## Recall@5 per question",
        "",
        "| Question | Expected | " + " | ".join(METHODS) + " |",
        "|---" * (len(METHODS) + 2) + "|",
    ]
    for q in questions:
        cells = [f"{per_question[q['id']][m][0]:.2f}" for m in METHODS]
        expected = ", ".join(q["expected"]["articles"])
        lines.append(f"| {q['id']} | {expected} | " + " | ".join(cells) + " |")
    report = "\n".join(lines)
    click.echo(report)
    if out:
        out.write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
