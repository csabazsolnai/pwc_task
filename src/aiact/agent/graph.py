"""The main agent graph.

    START → analyze ─(out of scope)──────────────────────────────────────────→ END
              │ (simple: one-step plan)          ┌──(more steps)──┐
              ├──────────────────────────────→ execute ◄──────────┘
              │ (complex)                         │ (plan done)
              └──→ plan ──────────────────────→ execute ──→ synthesize ──→ verify ─(ok)→ END
                                                  ▲            ▲              │
                                                  │            └─(rewrite)────┤
                                                  └──────(missing information)┘

- analyze: triage (intent, language, user profile). Out-of-scope questions are answered
  with a fixed reply; simple ones get a one-step plan (a single search), skipping `plan`.
- plan: the LLM breaks the question into tool steps; code then enforces rules the LLM
  does not reliably follow (at least one search step; classification first).
- execute: runs one step per pass and loops until the plan is done. Values that follow
  from other results (fine tier and deadline category from the classification, turnover
  from the profile) are set by code, not by the LLM.
- synthesize: writes the answer from the numbered sources and tool results.
- verify: code checks (citations, named provisions, amounts), then an LLM check for
  unsupported claims. On failure, one retry: search for missing information and answer
  again, or rewrite with the reviewer's feedback.

Each node records its duration in `trace`, for the UI and the load test.
"""

import json
import re
import time
from collections.abc import Callable
from datetime import date
from functools import wraps

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from aiact.agent import prompts
from aiact.agent.checks import check_answer
from aiact.agent.schemas import (
    Analysis,
    CalculateFineStep,
    ClassifyRiskStep,
    GetDeadlineStep,
    Plan,
    RagSearchStep,
    Verification,
)
from aiact.agent.state import AgentInput, AgentState
from aiact.config import get_settings, today
from aiact.corpus.chunk import approx_tokens
from aiact.llm import LLM, LLMOutputTruncated
from aiact.rag.evidence import Passage, format_for_prompt
from aiact.rag.graph import build_rag_graph
from aiact.tools.base import ToolResult
from aiact.tools.classify import classify_risk
from aiact.tools.deadlines import get_deadline
from aiact.tools.fines import calculate_fine

MAX_RETRIES = 1
EVIDENCE_TOKEN_BUDGET = 9000  # the prompt must fit 16k tokens with the answer


def timed(name: str) -> Callable:
    """Record each node's duration in the trace."""

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(state: AgentState) -> dict:
            start = time.perf_counter()
            update = fn(state)
            entry = {"node": name, "ms": round((time.perf_counter() - start) * 1000)}
            entry |= update.pop("_trace", {})
            update["trace"] = [entry]
            return update

        return wrapper

    return decorator


# --- routing (pure functions of the state, unit-tested) ---


def route_after_analyze(state: AgentState) -> str:
    return {"out_of_scope": END, "simple": "execute"}.get(state["intent"], "plan")


def route_after_execute(state: AgentState) -> str:
    return "execute" if state["step"] < len(state["plan"]) else "synthesize"


def route_after_verify(state: AgentState) -> str:
    verdict = state["verdict"]
    if verdict["ok"] or state.get("retries", 0) > MAX_RETRIES:
        return END
    return "execute" if verdict.get("missing") else "synthesize"


# --- plan rules enforced in code ---


_ASKS_ABOUT_TIME = re.compile(
    r"\b(when|since|until|deadline|date|dates|timeline|postpon\w*|delay\w*|apply from|"
    r"in force|by what time)\b",
    re.IGNORECASE,
)


def enforce_plan_rules(steps: list, question: str) -> list:
    """Rules the planner does not reliably follow (docs/decisions.md, entries 3, 5 and 11)."""
    steps = [s for s in steps]
    if not any(isinstance(s, RagSearchStep) for s in steps):
        steps.append(RagSearchStep(tool="rag_search", query=question[:200], purpose="sources"))
    # Dates: the planner often omitted get_deadline, even for "since when?". A
    # classification implies applicability dates, and questions about time need them.
    has_classification = any(isinstance(s, ClassifyRiskStep) for s in steps)
    if not any(isinstance(s, GetDeadlineStep) for s in steps) and (
        has_classification or _ASKS_ABOUT_TIME.search(question)
    ):
        steps.append(
            GetDeadlineStep(
                tool="get_deadline",
                category="from_classification" if has_classification else "all",
                purpose="application dates",
            )
        )
    # Classification first, so that deadline and fine steps can use its result.
    steps.sort(key=lambda s: 0 if isinstance(s, ClassifyRiskStep) else 1)
    # Drop exact duplicates the planner sometimes repeats.
    unique, seen = [], set()
    for s in steps:
        key = s.model_dump_json(exclude={"purpose"})
        if key not in seen:
            seen.add(key)
            unique.append(s)
    return unique[:6]


def _classification(state: AgentState) -> dict | None:
    for r in state.get("results", []):
        if r.tool == "classify_risk" and not r.error:
            return r.data
    return None


def _tool_summaries(results: list[ToolResult]) -> str:
    return "\n\n".join(
        f"{r.tool}({json.dumps(r.args, ensure_ascii=False)}):\n{r.error or r.summary}"
        for r in results
        if r.tool != "rag_search"
    )


def _within_budget(evidence: list[Passage]) -> list[Passage]:
    """Tool sources first (they back the figures), then search results, up to the budget."""
    ordered = [p for p in evidence if p.source == "tool"] + [
        p for p in evidence if p.source == "search"
    ]
    kept, used = [], 0
    for p in ordered:
        cost = approx_tokens(p.text)
        if used + cost > EVIDENCE_TOKEN_BUDGET and kept:
            continue
        kept.append(p)
        used += cost
    return kept


def build_agent_graph(llm: LLM | None = None, rag_graph=None):
    llm = llm or LLM()
    rag = rag_graph or build_rag_graph(llm)

    @timed("analyze")
    def analyze(state: AgentState) -> dict:
        question = state["question"]
        try:
            analysis = llm.structured(prompts.ANALYZE_SYSTEM, question, Analysis).value
        except LLMOutputTruncated:
            analysis = Analysis.model_validate(
                {
                    "intent": "complex",
                    "language": "en",
                    "profile": {
                        "role": "unknown",
                        "system_description": None,
                        "annual_turnover_eur": None,
                        "is_sme": None,
                    },
                }
            )
        update: dict = {
            "intent": analysis.intent,
            "language": analysis.language,
            "profile": analysis.profile,
            "step": 0,
            "retries": 0,
            "_trace": {"intent": analysis.intent, "language": analysis.language},
        }
        if analysis.intent == "out_of_scope":
            update["answer"] = prompts.OUT_OF_SCOPE_ANSWER.get(
                analysis.language, prompts.OUT_OF_SCOPE_ANSWER["en"]
            )
        elif analysis.intent == "simple":
            # One search, no planner; the code rules still apply (e.g. dates for "when?").
            update["plan"] = enforce_plan_rules(
                [RagSearchStep(tool="rag_search", query=question[:200], purpose="answer")],
                question,
            )
        return update

    @timed("plan")
    def plan(state: AgentState) -> dict:
        try:
            steps = llm.structured(
                prompts.PLAN_SYSTEM,
                prompts.plan_user_message(state["question"], state["profile"].model_dump_json()),
                Plan,
            ).value.steps
        except LLMOutputTruncated:
            steps = []
        steps = enforce_plan_rules(steps, state["question"])
        return {
            "plan": steps,
            "_trace": {"plan": [s.model_dump(exclude={"purpose"}) for s in steps]},
        }

    def run_step(step, state: AgentState) -> tuple[ToolResult, list[Passage]]:
        profile = state["profile"]
        classification = _classification(state)
        if isinstance(step, RagSearchStep):
            out = rag.invoke({"query": step.query})
            result = ToolResult(
                "rag_search",
                {"query": step.query},
                f"{len(out['evidence'])} passages"
                + ("" if out["sufficient"] else " (search judged insufficient)"),
                data={
                    "tried": out["tried"],
                    "sufficient": out["sufficient"],
                    "trace": out["trace"],
                },
            )
            return result, out["evidence"]
        if isinstance(step, ClassifyRiskStep):
            description = step.description or profile.system_description or state["question"]
            result = classify_risk(description, step.role or profile.role, llm=llm)
        elif isinstance(step, GetDeadlineStep):
            # The classification, if there is one, decides the category (not the planner).
            category = classification["deadline_category"] if classification else step.category
            if category == "from_classification":
                category = "all"
            planned = None
            if profile.planned_date:
                try:
                    planned = date.fromisoformat(profile.planned_date)
                except ValueError:
                    planned = None
            result = get_deadline(category, planned_date=planned)
        elif isinstance(step, CalculateFineStep):
            violation = step.violation
            if classification and classification["fine_tier"]:
                violation = classification["fine_tier"]
            if violation == "from_classification":
                violation = "all"
            result = calculate_fine(
                violation, profile.annual_turnover_eur, sme=bool(profile.is_sme)
            )
        else:  # pragma: no cover - the schema allows only the four tools
            raise ValueError(step)
        return result, result.evidence

    @timed("execute")
    def execute(state: AgentState) -> dict:
        step = state["plan"][state["step"]]
        result, evidence = run_step(step, state)
        return {
            "step": state["step"] + 1,
            "results": [result],
            "evidence": evidence,
            "_trace": {
                "tool": result.tool,
                "args": result.args,
                "error": result.error,
                "evidence": [p.ref for p in evidence],
                # the RAG subgraph's own steps, with timings
                "steps": result.data.get("trace", []) if result.tool == "rag_search" else [],
            },
        }

    def _context(state: AgentState) -> tuple[list[Passage], str, str]:
        evidence = _within_budget(state.get("evidence", []))
        return evidence, format_for_prompt(evidence), _tool_summaries(state.get("results", []))

    @timed("synthesize")
    def synthesize(state: AgentState) -> dict:
        evidence, evidence_text, tool_text = _context(state)
        language = {"hu": "Hungarian"}.get(state.get("language", "en"), "English")
        # Stream the answer: with stream_mode="custom", callers (the API) receive each token
        # as it is generated; otherwise the writes are ignored.
        write = get_stream_writer()
        write({"type": "answer_start", "attempt": state.get("retries", 0) + 1})
        result = llm.complete_stream(
            prompts.SYNTHESIZE_SYSTEM.format(today=f"{today():%-d %B %Y}", language=language),
            prompts.synthesize_user_message(
                state["question"],
                state["profile"].model_dump_json(),
                tool_text,
                evidence_text,
                state.get("feedback", ""),
            ),
            on_token=lambda text: write({"type": "token", "text": text}),
        )
        return {
            "answer": result.text,
            "_trace": {
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
                "sources": [p.ref for p in evidence],
                "truncated": result.truncated,
                "first_token_ms": round(result.first_token_s * 1000)
                if result.first_token_s is not None
                else None,
            },
        }

    @timed("verify")
    def verify(state: AgentState) -> dict:
        evidence, evidence_text, tool_text = _context(state)
        problems = check_answer(state["answer"], evidence, tool_text)
        missing: list[str] = []
        if get_settings().verify_llm:
            try:
                review = llm.structured(
                    prompts.VERIFY_SYSTEM,
                    prompts.verify_user_message(
                        state["question"], state["answer"], tool_text, evidence_text
                    ),
                    Verification,
                    max_tokens=400,
                ).value
                problems += [f"Unsupported: {c}" for c in review.unsupported_claims]
                already = {s.query for s in state["plan"] if isinstance(s, RagSearchStep)}
                missing = [q for q in dict.fromkeys(review.missing_information) if q not in already]
            except LLMOutputTruncated:
                pass
        ok = not problems and not missing
        update: dict = {
            "verdict": {"ok": ok, "problems": problems, "missing": missing},
            "retries": state.get("retries", 0) + 1,
            "_trace": {"ok": ok, "problems": problems, "missing": missing},
        }
        if not ok:
            update["feedback"] = "\n".join(f"- {p}" for p in problems + missing)
            if missing and update["retries"] <= MAX_RETRIES:
                extra = [
                    RagSearchStep(tool="rag_search", query=q[:200], purpose="verifier")
                    for q in missing
                ]
                update["plan"] = state["plan"] + extra  # execute continues at `step`
        return update

    graph = StateGraph(AgentState, input_schema=AgentInput)
    graph.add_node("analyze", analyze)
    graph.add_node("plan", plan)
    graph.add_node("execute", execute)
    graph.add_node("synthesize", synthesize)
    graph.add_node("verify", verify)
    graph.add_edge(START, "analyze")
    graph.add_conditional_edges("analyze", route_after_analyze, ["plan", "execute", END])
    graph.add_edge("plan", "execute")
    graph.add_conditional_edges("execute", route_after_execute, ["execute", "synthesize"])
    graph.add_edge("synthesize", "verify")
    graph.add_conditional_edges("verify", route_after_verify, ["execute", "synthesize", END])
    return graph.compile(name="aiact_agent")


def final_answer(state: dict) -> str:
    """The answer with the cited sources listed and the disclaimer, for display."""
    import re

    answer = state.get("answer", "")
    if state.get("intent") == "out_of_scope":
        return answer
    evidence = _within_budget(state.get("evidence", []))
    cited = sorted(
        {int(n) for n in re.findall(r"\[(\d+)\]", answer) if 1 <= int(n) <= len(evidence)}
    )
    lines = [answer, ""]
    if cited:
        lines.append("**Sources**")
        lines += [f"[{n}] {evidence[n - 1].ref} — {evidence[n - 1].title}" for n in cited]
        lines.append("")
    lines.append(prompts.DISCLAIMER.get(state.get("language", "en"), prompts.DISCLAIMER["en"]))
    return "\n".join(lines)
