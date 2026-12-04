"""Retrieval with the queries the agent would actually send.

For each question, the `analyze` and `plan` prompts (same as the agent) produce a plan;
its `rag_search` steps are the queries. Each query retrieves its top 5 chunks, and the
union over a question's queries is scored against the expected provisions. The raw
question (top 5) is shown alongside for comparison.

The generated queries are cached in a JSON file, so reruns retrieve with identical
queries; delete the file (or pass --regenerate) to ask the model again.

    python scripts/eval_retrieval_planned.py [--set eval/dev_set.yaml] [--out report.md]
"""

import json
import statistics
from pathlib import Path

import click
import yaml
from eval_retrieval import METHODS, parse_expected

from aiact.agent.prompts import ANALYZE_SYSTEM, PLAN_SYSTEM, plan_user_message
from aiact.agent.schemas import Analysis, Plan
from aiact.index import store
from aiact.llm import LLM, LLMOutputTruncated

K = 5


def planner_queries(question: str, llm: LLM) -> list[str]:
    try:
        analysis = llm.structured(ANALYZE_SYSTEM, question, Analysis).value
        plan = llm.structured(
            PLAN_SYSTEM, plan_user_message(question, analysis.profile.model_dump_json()), Plan
        ).value
    except LLMOutputTruncated as error:
        click.echo(f"planning failed ({error}); using the question as the query", err=True)
        return [question]
    queries = [s.query for s in plan.steps if s.tool == "rag_search"]
    return queries or [question]


@click.command()
@click.option("--set", "set_path", type=click.Path(path_type=Path), default="eval/dev_set.yaml")
@click.option("--cache", type=click.Path(path_type=Path), default=None)
@click.option("--regenerate", is_flag=True)
@click.option("--out", type=click.Path(path_type=Path))
def main(set_path: Path, cache: Path | None, regenerate: bool, out: Path | None) -> None:
    questions = [q for q in yaml.safe_load(set_path.read_text()) if q["expected"].get("articles")]
    cache = cache or Path(f"docs/results/planner_queries_{set_path.stem}.json")
    queries: dict[str, list[str]] = (
        json.loads(cache.read_text()) if cache.exists() and not regenerate else {}
    )
    missing = [q for q in questions if q["id"] not in queries]
    if missing:
        llm = LLM()
        for q in missing:
            queries[q["id"]] = planner_queries(q["question"], llm)
        cache.write_text(json.dumps(queries, indent=2, ensure_ascii=False) + "\n")

    rows: dict[str, dict[str, list[float]]] = {m: {"raw": [], "planned": []} for m in METHODS}
    per_q: dict[str, dict[str, float]] = {}
    with store.connect() as conn:
        for q in questions:
            expected = {parse_expected(r) for r in q["expected"]["articles"]}
            per_q[q["id"]] = {}
            for name, method in METHODS.items():
                raw = {(h.chunk.kind, h.chunk.number) for h in method(conn, q["question"], K)}
                planned = {
                    (h.chunk.kind, h.chunk.number)
                    for query in queries[q["id"]]
                    for h in method(conn, query, K)
                }
                rows[name]["raw"].append(len(raw & expected) / len(expected))
                rows[name]["planned"].append(len(planned & expected) / len(expected))
                per_q[q["id"]][name] = rows[name]["planned"][-1]

    n_queries = [len(queries[q["id"]]) for q in questions]
    lines = [
        f"# Retrieval with planner queries ({set_path.name}, {len(questions)} questions)",
        "",
        f"Top {K} chunks per query; recall of the expected provisions (article/annex level). "
        f"The planner wrote {statistics.mean(n_queries):.1f} search queries per question on "
        f"average (cached in `{cache}`).",
        "",
        f"| Method | Raw question, recall@{K} | Planner queries, recall (union of top {K}) |",
        "|---|---|---|",
    ]
    for name in METHODS:
        raw, planned = statistics.mean(rows[name]["raw"]), statistics.mean(rows[name]["planned"])
        lines.append(f"| {name} | {raw:.2f} | {planned:.2f} |")
    lines += ["", "## Per question (planner queries)", ""]
    lines += [
        "| Question | Queries | " + " | ".join(METHODS) + " |",
        "|---" * (len(METHODS) + 2) + "|",
    ]
    for q in questions:
        qs = "<br>".join(queries[q["id"]])
        lines.append(
            f"| {q['id']} | {qs} | "
            + " | ".join(f"{per_q[q['id']][m]:.2f}" for m in METHODS)
            + " |"
        )
    report = "\n".join(lines)
    click.echo(report)
    if out:
        out.write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
