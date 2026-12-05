"""Compare reproduced results with the committed ones (the numbers in the README).

    python3 scripts/compare_results.py quality results/quality
    python3 scripts/compare_results.py performance results/performance

Standard library only, so it runs on the host without the project's dependencies.
"""

import json
import statistics
import sys
from pathlib import Path

COMMITTED = Path("docs/results")
RETRIEVAL = "hybrid, 1 chunk/article"  # the method the agent uses


def _load(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def _ratio(text: str) -> float:
    a, b = text.split("/")
    return int(a) / int(b)


AGENT_METRICS = [
    ("Answered fully correctly (of 15)", lambda s: s["correct"]),
    ("Triage", lambda s: _ratio(s["intent"])),
    ("Risk category", lambda s: _ratio(s["risk_category"])),
    ("Evidence recall", lambda s: float(s["evidence_recall"])),
    ("Citation recall", lambda s: float(s["cited_recall"])),
    ("Key facts found", lambda s: _ratio(s["facts"])),
]


def _runs(runs: list[dict] | None, get) -> str:
    if not runs:
        return "–"
    values = [get(r["summary"]) for r in runs]
    return f"{statistics.mean(values):.2f} ({min(values):.2f}–{max(values):.2f})"


def _table(title: str, rows: list[tuple[str, str, str]]) -> None:
    width = max(len(r[0]) for r in rows)
    print(f"\n{title}\n")
    print(f"  {'':{width}}  {'committed':>22}  {'reproduced':>22}")
    for name, committed, reproduced in rows:
        print(f"  {name:{width}}  {committed:>22}  {reproduced:>22}")


def quality(out: Path) -> None:
    rows = []
    for name in ("retrieval", "dev", "test"):
        for mode, label in (("question_mode", "as asked"), ("planner_mode", "planner's queries")):
            if name == "retrieval" and mode == "planner_mode":
                continue
            values = []
            for root in (COMMITTED, out):
                data = _load(root / f"retrieval_{name}.json")
                values.append(
                    f"{data['methods'][RETRIEVAL][mode]['recall@5']:.2f}" if data else "–"
                )
            rows.append((f"{name} set, {label}", *values))
    _table(f"Retrieval: recall@5 ({RETRIEVAL})", rows)

    for name in ("dev", "test"):
        committed = _load(COMMITTED / "final" / f"agent_{name}_x3.json")
        reproduced = next(iter(sorted(out.glob(f"agent_{name}_x*.json"))), None)
        reproduced = _load(reproduced) if reproduced else None
        rows = [(m, _runs(committed, get), _runs(reproduced, get)) for m, get in AGENT_METRICS]
        _table(f"End to end, {name} set: mean (min–max) over runs", rows)
    print(
        "\nvLLM is not fully deterministic under concurrent batching: expect end-to-end values "
        "within or near the committed range, and identical retrieval values."
    )


def performance(out: Path) -> None:
    rows = []
    for name in ("loadtest_checkfix", "loadtest_checkfix_high"):
        committed, reproduced = _load(COMMITTED / f"{name}.json"), _load(out / f"{name}.json")
        if not committed:
            continue
        mine = {lv["concurrency"]: lv for lv in (reproduced or {}).get("levels", [])}
        for lv in committed["levels"]:
            c = lv["concurrency"]

            def fmt(level):
                if not level:
                    return "–"
                lat = level["latency_s"]
                return (
                    f"{lat['p50']:.1f} / {lat['p95']:.1f} s, {level['throughput_per_min']:.0f}/min"
                )

            rows.append((f"{c} in flight", fmt(lv), fmt(mine.get(c))))
    _table("Load test: p50 / p95 latency, throughput", rows)
    print(
        "\nThe committed numbers were measured on one RTX 4090; latency depends on the GPU "
        "and on what else runs on it."
    )


if __name__ == "__main__":
    kind, out = sys.argv[1], Path(sys.argv[2])
    {"quality": quality, "performance": performance}[kind](out)
