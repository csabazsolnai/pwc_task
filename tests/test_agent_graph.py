"""Main graph: routing, plan rules and code checks (no LLM, no database)."""

from langgraph.graph import END

from aiact.agent.checks import amounts, check_answer
from aiact.agent.graph import (
    enforce_plan_rules,
    route_after_analyze,
    route_after_execute,
    route_after_verify,
)
from aiact.agent.schemas import CalculateFineStep, ClassifyRiskStep, RagSearchStep
from aiact.agent.state import merge_evidence
from aiact.rag.evidence import Passage


def _passage(number: str, text: str = "", matched=None) -> Passage:
    return Passage(f"Article {number}", "article", number, "", None, False, matched or [], text)


def test_route_after_analyze():
    assert route_after_analyze({"intent": "out_of_scope"}) == END
    assert route_after_analyze({"intent": "simple"}) == "execute"  # skips the planner
    assert route_after_analyze({"intent": "complex"}) == "plan"


def test_route_after_execute_loops_until_the_plan_is_done():
    plan = [object(), object()]
    assert route_after_execute({"plan": plan, "step": 1}) == "execute"
    assert route_after_execute({"plan": plan, "step": 2}) == "synthesize"


def test_route_after_verify():
    ok = {"ok": True, "problems": [], "missing": []}
    missing = {"ok": False, "problems": [], "missing": ["q"]}
    wrong = {"ok": False, "problems": ["p"], "missing": []}
    assert route_after_verify({"verdict": ok, "retries": 1}) == END
    assert route_after_verify({"verdict": missing, "retries": 1}) == "execute"
    assert route_after_verify({"verdict": wrong, "retries": 1}) == "synthesize"
    assert route_after_verify({"verdict": wrong, "retries": 2}) == END  # one retry only


def test_plan_rules_add_a_search_and_put_classification_first():
    steps = [
        CalculateFineStep(tool="calculate_fine", violation="from_classification", purpose=""),
        ClassifyRiskStep(tool="classify_risk", description="x", role="provider", purpose=""),
    ]
    out = enforce_plan_rules(steps, "Can we use emotion recognition on staff?")
    assert [s.tool for s in out] == [
        "classify_risk",
        "calculate_fine",
        "rag_search",
        "get_deadline",  # a classification implies dates
    ]
    assert isinstance(out[2], RagSearchStep)


def test_plan_rules_add_dates_for_questions_about_time():
    search = RagSearchStep(tool="rag_search", query="AI literacy", purpose="")
    out = enforce_plan_rules([search], "What does the Act require on AI literacy, and since when?")
    assert out[-1].tool == "get_deadline" and out[-1].category == "all"
    assert len(enforce_plan_rules([search], "What is AI literacy?")) == 1


def test_plan_rules_drop_duplicates():
    step = RagSearchStep(tool="rag_search", query="q", purpose="a")
    again = RagSearchStep(tool="rag_search", query="q", purpose="b")
    assert len(enforce_plan_rules([step, again], "question")) == 1


def test_merge_evidence_keeps_one_passage_per_article():
    merged = merge_evidence(
        [_passage("26", matched=["Article 26(1)"])],
        [
            _passage("26", matched=["Article 26(7)"]),
            _passage("99"),
        ],
    )
    assert [p.ref for p in merged] == ["Article 26", "Article 99"]
    assert merged[0].matched == ["Article 26(1)", "Article 26(7)"]


def test_amounts_are_normalised():
    assert amounts("EUR 15 000 000, €60 million, EUR 7.5 million, EUR 600,000") == {
        15_000_000,
        60_000_000,
        7_500_000,
        600_000,
    }


def test_amounts_do_not_span_line_breaks():
    # Regression: this crashed 8 requests in the first load test (ValueError).
    assert amounts("up to EUR 7 500 000\n4. Next point") == {7_500_000}
    assert amounts("EUR 1,500,000\n3") == {1_500_000}


def test_check_answer_catches_ungrounded_citations_provisions_and_amounts():
    evidence = [_passage("99", "fines of up to EUR 15 000 000")]
    assert check_answer("The cap is EUR 15 million [1] under Article 99.", evidence, "") == []
    problems = check_answer("See Article 49 [2]; the fine is EUR 20 million.", evidence, "")
    assert len(problems) == 3  # bad citation, unknown provision, ungrounded amount


def test_provisions_named_inside_a_source_are_grounded():
    # Regression: Annex III's text refers to Article 6(2); citing it caused a needless rewrite.
    annex = Passage("Annex III", "annex", "III", "", None, False, [], "referred to in Article 6(2)")
    assert check_answer("High-risk under Annex III [1] and Article 6(2) [1].", [annex], "") == []
    assert check_answer("See Article 49 [1].", [annex], "") != []
