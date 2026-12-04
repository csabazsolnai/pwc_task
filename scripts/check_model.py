"""M0 check: can the local model triage questions and produce valid plans?

Runs the `analyze` and `plan` prompts on five sample questions against the vLLM server
and compares the output with what we expect. Usage:

    python scripts/check_model.py [--thinking] [--out results.md]
"""

from dataclasses import dataclass, field

import click

from aiact.agent.prompts import ANALYZE_SYSTEM, PLAN_SYSTEM, plan_user_message
from aiact.agent.schemas import Analysis, Plan
from aiact.llm import LLM


@dataclass
class Case:
    question: str
    intent: str
    language: str = "en"
    tools: set[str] = field(default_factory=set)  # tools the plan must include
    role: str | None = None
    turnover: float | None = None
    violations: set[str] = field(default_factory=set)  # acceptable calculate_fine violations


CASES = [
    Case("What counts as an AI system under the AI Act?", "simple", tools={"rag_search"}),
    Case(
        "We are building a CV screening tool that ranks job applicants and plan to launch it "
        "in March 2027. What applies to us, by when, and what is the maximum fine if we ignore "
        "it? Our annual worldwide turnover is 2 billion euros.",
        "complex",
        tools={"classify_risk", "get_deadline", "calculate_fine", "rag_search"},
        role="provider",
        turnover=2e9,
        violations={"other_obligation", "from_classification"},
    ),
    Case("Is it GDPR compliant to keep customer emails for five years?", "out_of_scope"),
    Case(
        "Our website has a customer service chatbot that we bought from a vendor. Do we have "
        "to tell customers that they are talking to an AI?",
        "complex",
        tools={"rag_search"},
        role="deployer",
    ),
    Case(
        "Mekkora a maximális bírság, ha egy cég tiltott MI-gyakorlatot alkalmaz?",
        "complex",
        language="hu",
        tools={"calculate_fine"},
        violations={"prohibited_practice"},
    ),
]


def check(case: Case, analysis: Analysis, plan: Plan | None) -> list[str]:
    problems = []
    if analysis.intent != case.intent:
        problems.append(f"intent {analysis.intent} (expected {case.intent})")
    if analysis.language != case.language:
        problems.append(f"language {analysis.language}")
    if case.role and analysis.profile.role != case.role:
        problems.append(f"role {analysis.profile.role} (expected {case.role})")
    if case.turnover and analysis.profile.annual_turnover_eur != case.turnover:
        problems.append(f"turnover {analysis.profile.annual_turnover_eur}")
    if plan:
        missing = case.tools - {s.tool for s in plan.steps}
        if missing:
            problems.append(f"plan missing {sorted(missing)}")
        for s in plan.steps:
            if (
                s.tool == "calculate_fine"
                and case.violations
                and s.violation not in case.violations
            ):
                problems.append(
                    f"fine violation {s.violation} (expected one of {sorted(case.violations)})"
                )
    return problems


@click.command()
@click.option("--thinking", is_flag=True, help="Enable the model's thinking mode.")
@click.option("--out", type=click.Path(), help="Also write the report to this Markdown file.")
def main(thinking: bool, out: str | None) -> None:
    llm = LLM()
    lines = [f"# Model check (thinking={'on' if thinking else 'off'})", ""]
    passed, total_latency, total_tokens = 0, 0.0, 0

    for i, case in enumerate(CASES, 1):
        analysis = llm.structured(ANALYZE_SYSTEM, case.question, Analysis, thinking)
        latency = analysis.latency_s
        tokens = analysis.completion_tokens
        plan = None
        if analysis.value.intent != "out_of_scope":
            # Plan even for "simple" so we see what the planner does with it.
            plan_result = llm.structured(
                PLAN_SYSTEM,
                plan_user_message(case.question, analysis.value.profile.model_dump_json()),
                Plan,
                thinking,
            )
            plan = plan_result.value
            latency += plan_result.latency_s
            tokens += plan_result.completion_tokens

        problems = check(case, analysis.value, plan)
        passed += not problems
        total_latency += latency
        total_tokens += tokens

        lines += [
            f"## {i}. {case.question}",
            f"- Result: {'PASS' if not problems else 'FAIL: ' + '; '.join(problems)}",
            f"- Latency: {latency:.1f} s, completion tokens: {tokens}",
            f"- Analysis: `{analysis.value.model_dump_json()}`",
        ]
        if plan:
            lines.append("- Plan:")
            lines += [f"  - `{s.model_dump_json()}`" for s in plan.steps]
        lines.append("")

    lines.append(
        f"**{passed}/{len(CASES)} passed; total latency {total_latency:.1f} s; "
        f"{total_tokens} completion tokens.**"
    )
    report = "\n".join(lines)
    click.echo(report)
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(report + "\n")


if __name__ == "__main__":
    main()
