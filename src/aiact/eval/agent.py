"""End-to-end evaluation: run the agent on each question and score every stage.

One run, scored at several points of the final state, so a failure shows where it
happened (see eval/README.md):

- intent: the `analyze` node's triage;
- risk category: the `classify_risk` tool;
- evidence recall: expected provisions among all collected evidence (search and tools);
- facts / must_not: values the final answer must and must not contain;
- citations: expected provisions named in the final answer.

Diagnosis per question: if every expected provision was in the evidence but a fact is
wrong or missing, the answering model is at fault ("generation"); if evidence was
missing, planning or retrieval is ("evidence").

"Today" is fixed to the evaluation date, so date answers are reproducible.
"""

import re
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime

from aiact.agent.checks import amounts, provisions
from aiact.agent.graph import build_agent_graph, final_answer
from aiact.config import get_settings
from aiact.eval.dataset import Fact, Question, parse_ref

EVAL_DATE = date(2026, 12, 4)


# --- matching facts in an answer ---


def _alternatives(value) -> list:
    return value if isinstance(value, list) else [value]


def _plain_amounts(text: str) -> set[int]:
    """Amounts without a currency sign: '60 million', '60,000,000'."""
    found = set()
    for number, scale in re.findall(r"(\d[\d,.\s]*\d|\d)\s*(million|billion)?", text, re.I):
        digits = number.replace(" ", "").replace(",", "")
        try:
            if scale:
                found.add(round(float(digits) * (1e9 if scale.lower() == "billion" else 1e6)))
            elif "." not in digits:
                found.add(int(digits))
        except ValueError:
            continue
    return found


def _date_forms(value: str) -> list[str]:
    d = datetime.strptime(value, "%d %B %Y").date()
    return [
        f"{d.day} {d:%B %Y}",
        f"{d:%B} {d.day}, {d.year}",
        f"{d:%B} {d.day} {d.year}",
        d.isoformat(),
        f"{d.day:02d}.{d.month:02d}.{d.year}",
    ]


def fact_present(fact: Fact, answer: str) -> bool:
    text = " ".join(answer.split())
    lowered = text.lower()
    for value in _alternatives(fact.value):
        if fact.kind == "amount":
            if int(value) in amounts(text) | _plain_amounts(text):
                return True
        elif fact.kind == "date":
            if any(form.lower() in lowered for form in _date_forms(str(value))):
                return True
        elif str(value).lower() in lowered:
            return True
    return False


# --- running and scoring ---


@dataclass
class QuestionResult:
    id: str
    type: str
    question: str
    answer: str
    intent: str
    intent_ok: bool | None
    risk_category: str | None
    risk_ok: bool | None
    evidence: list[str]
    evidence_recall: float | None
    cited_recall: float | None
    facts_found: list[bool]
    must_not_found: list[str]
    verdict_ok: bool | None
    retries: int
    latency_s: float
    trace: list[dict] = field(default_factory=list)
    error: str = ""

    @property
    def facts_ok(self) -> bool:
        return all(self.facts_found) and not self.must_not_found

    @property
    def diagnosis(self) -> str:
        if self.error:
            return "error"
        if self.intent_ok is False:
            return "triage"
        if self.facts_ok and self.risk_ok is not False:
            return "ok"
        if self.risk_ok is False:
            return "classification"
        if self.evidence_recall is not None and self.evidence_recall < 1:
            return "evidence"
        return "generation"


def _classification(state: dict) -> str | None:
    for r in state.get("results", []):
        if r.tool == "classify_risk" and not r.error:
            return r.data["category"]
    return None


def score(q: Question, state: dict, latency: float) -> QuestionResult:
    answer = final_answer(state)  # with the appended source list, as the user sees it
    # Facts are matched in the answer text only: the appended source list repeats article
    # titles ("... obligations for providers and deployers ...") that would match facts.
    body = state.get("answer", "")
    expected = q.expected
    keys = {p.key for p in state.get("evidence", [])}
    wanted = {parse_ref(r) for r in expected.articles}
    risk = _classification(state)
    # None = not applicable: no category expected, or no classification ran (the simple
    # path answers from search alone; whether that was right shows in the facts).
    risk_ok = None
    if expected.risk_category and risk is not None:
        risk_ok = risk == expected.risk_category
    return QuestionResult(
        id=q.id,
        type=q.type,
        question=q.text,
        answer=answer,
        intent=state.get("intent", ""),
        intent_ok=state.get("intent") in expected.intent if expected.intent else None,
        risk_category=risk,
        risk_ok=risk_ok,
        evidence=[p.ref for p in state.get("evidence", [])],
        evidence_recall=len(wanted & keys) / len(wanted) if wanted else None,
        cited_recall=len(wanted & provisions(answer)) / len(wanted) if wanted else None,
        facts_found=[fact_present(f, body) for f in expected.facts],
        must_not_found=[str(f.value) for f in expected.must_not if fact_present(f, body)],
        verdict_ok=(state.get("verdict") or {}).get("ok"),
        retries=max(0, state.get("retries", 0) - 1),
        latency_s=latency,
        trace=state.get("trace", []),
    )


def run(questions: list[Question], workers: int = 4) -> list[QuestionResult]:
    get_settings().today = EVAL_DATE  # reproducible "today" for date answers
    graph = build_agent_graph()

    def one(q: Question) -> QuestionResult:
        start = time.perf_counter()
        try:
            state = graph.invoke({"question": q.text})
        except Exception as error:  # a crash is a result, not the end of the evaluation
            return QuestionResult(
                q.id, q.type, q.text, "", "", False, None, None, [], None, None, [], [],
                None, 0, time.perf_counter() - start, error=repr(error),
            )  # fmt: skip
        return score(q, state, time.perf_counter() - start)

    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(one, questions))


def _rate(values: list[bool | None]) -> str:
    known = [v for v in values if v is not None]
    return f"{sum(known)}/{len(known)}" if known else "-"


def _mean(values: list[float | None]) -> str:
    known = [v for v in values if v is not None]
    return f"{statistics.mean(known):.2f}" if known else "-"


def summary(results: list[QuestionResult]) -> dict:
    facts = [f for r in results for f in r.facts_found]
    return {
        "questions": len(results),
        "correct": sum(r.diagnosis == "ok" for r in results),
        "intent": _rate([r.intent_ok for r in results]),
        "risk_category": _rate([r.risk_ok for r in results]),
        "evidence_recall": _mean([r.evidence_recall for r in results]),
        "cited_recall": _mean([r.cited_recall for r in results]),
        "facts": f"{sum(facts)}/{len(facts)}",
        "must_not_violations": sum(bool(r.must_not_found) for r in results),
        "verifier_ok": _rate([r.verdict_ok for r in results]),
        "retries": sum(r.retries for r in results),
        "latency_p50_s": statistics.median(r.latency_s for r in results),
        "diagnosis": {
            d: sum(r.diagnosis == d for r in results)
            for d in ("ok", "triage", "classification", "evidence", "generation", "error")
        },
    }


def report(set_name: str, results: list[QuestionResult], config: str) -> str:
    s = summary(results)
    lines = [
        f"# End-to-end evaluation: {set_name} set ({config})",
        "",
        f"Evaluation date (today): {EVAL_DATE:%-d %B %Y}.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Questions answered correctly (all facts, no wrong values, right category) | "
        f"{s['correct']}/{s['questions']} |",
        f"| Triage (intent) | {s['intent']} |",
        f"| Risk category | {s['risk_category']} |",
        f"| Evidence recall (expected provisions collected) | {s['evidence_recall']} |",
        f"| Citation recall (expected provisions named in the answer) | {s['cited_recall']} |",
        f"| Facts found | {s['facts']} |",
        f"| Answers with a known-wrong value | {s['must_not_violations']} |",
        f"| Verifier accepted the final answer | {s['verifier_ok']} |",
        f"| Verifier retries | {s['retries']} |",
        f"| Median latency (4 questions in parallel) | {s['latency_p50_s']:.1f} s |",
        "",
        "Diagnosis: " + ", ".join(f"{k} {v}" for k, v in s["diagnosis"].items() if v),
        "",
        "| Question | Type | Intent | Risk category | Evidence | Cited | Facts | Wrong values "
        "| Verifier | Time | Diagnosis |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]

    def mark(v: bool | None) -> str:
        return "–" if v is None else ("✓" if v else "✗")

    for r in results:
        risk = f"{mark(r.risk_ok)} {r.risk_category or ''}".strip()
        ev = "–" if r.evidence_recall is None else f"{r.evidence_recall:.2f}"
        ci = "–" if r.cited_recall is None else f"{r.cited_recall:.2f}"
        facts = f"{sum(r.facts_found)}/{len(r.facts_found)}" if r.facts_found else "–"
        lines.append(
            f"| {r.id} | {r.type} | {mark(r.intent_ok)} {r.intent} | {risk} | {ev} | {ci} | "
            f"{facts} | {', '.join(r.must_not_found) or '–'} | {mark(r.verdict_ok)} | "
            f"{r.latency_s:.0f} s | {r.diagnosis} |"
        )
    return "\n".join(lines) + "\n"


def to_json(set_name: str, results: list[QuestionResult], config: str) -> dict:
    return {
        "set": set_name,
        "config": config,
        "summary": summary(results),
        "questions": [
            {k: v for k, v in r.__dict__.items() if k != "trace"}
            | {"diagnosis": r.diagnosis, "facts_ok": r.facts_ok}
            for r in results
        ],
    }


def repeated_report(set_name: str, runs: list[list[QuestionResult]], config: str) -> str:
    """Mean and range over repeated runs, and how often each question was answered correctly.

    vLLM is not deterministic under concurrent batching even at temperature 0, so a single
    run of 15 questions varies by a few questions; differences smaller than the range
    between runs are noise.
    """
    summaries = [summary(r) for r in runs]

    def stat(values: list[float], fmt: str = "{:.2f}") -> str:
        return (
            f"{fmt.format(statistics.mean(values))} "
            f"({fmt.format(min(values))}–{fmt.format(max(values))})"
        )

    def ratio(text: str) -> float:
        a, b = text.split("/")
        return int(a) / int(b) if int(b) else 0.0

    lines = [
        f"# End-to-end evaluation: {set_name} set, {len(runs)} runs ({config})",
        "",
        f"Evaluation date (today): {EVAL_DATE:%-d %B %Y}. Mean (min–max) over runs.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Questions answered correctly | "
        f"{stat([s['correct'] for s in summaries], '{:.1f}')} of {summaries[0]['questions']} |",
        f"| Triage (intent) accuracy | {stat([ratio(s['intent']) for s in summaries])} |",
        f"| Risk category accuracy | "
        f"{stat([ratio(s['risk_category']) for s in summaries if s['risk_category'] != '-'])} |",
        f"| Evidence recall | {stat([float(s['evidence_recall']) for s in summaries])} |",
        f"| Citation recall | {stat([float(s['cited_recall']) for s in summaries])} |",
        f"| Facts found (share) | {stat([ratio(s['facts']) for s in summaries])} |",
        f"| Answers with a known-wrong value | "
        f"{stat([s['must_not_violations'] for s in summaries], '{:.1f}')} |",
        f"| Retries (code checks) | {stat([s['retries'] for s in summaries], '{:.1f}')} |",
        f"| Median latency (4 in parallel) | "
        f"{stat([s['latency_p50_s'] for s in summaries], '{:.1f}')} s |",
        "",
        "## Per question: runs answered correctly, and the most common diagnosis otherwise",
        "",
        "| Question | Type | Correct | Failure diagnosis |",
        "|---|---|---|---|",
    ]
    for i, first in enumerate(runs[0]):
        per_run = [run[i] for run in runs]
        correct = sum(r.diagnosis == "ok" for r in per_run)
        failures = [r.diagnosis for r in per_run if r.diagnosis != "ok"]
        common = max(set(failures), key=failures.count) if failures else "–"
        lines.append(f"| {first.id} | {first.type} | {correct}/{len(runs)} | {common} |")
    return "\n".join(lines) + "\n"
