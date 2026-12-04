import pytest
from pydantic import ValidationError

from aiact.agent.schemas import CalculateFineStep, Plan


def test_plan_parses_steps_by_tool():
    plan = Plan.model_validate(
        {
            "steps": [
                {
                    "tool": "classify_risk",
                    "description": "CV ranking",
                    "role": "provider",
                    "purpose": "x",
                },
                {"tool": "calculate_fine", "violation": "from_classification", "purpose": "y"},
            ]
        }
    )
    assert isinstance(plan.steps[1], CalculateFineStep)


def test_plan_rejects_unknown_tool():
    with pytest.raises(ValidationError):
        Plan.model_validate({"steps": [{"tool": "web_search", "query": "x", "purpose": "y"}]})


def test_plan_rejects_wrong_arguments_for_tool():
    with pytest.raises(ValidationError):
        Plan.model_validate({"steps": [{"tool": "get_deadline", "query": "x", "purpose": "y"}]})


def test_plan_requires_at_least_one_step():
    with pytest.raises(ValidationError):
        Plan.model_validate({"steps": []})
