"""Structured outputs the LLM must produce. vLLM enforces these schemas during decoding."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

Role = Literal["provider", "deployer", "importer", "distributor", "unknown"]

RiskCategory = Literal[
    "prohibited",
    "high_risk_annex_iii",  # standalone high-risk use cases
    "high_risk_annex_i",  # safety component of a regulated product
    "transparency",  # Article 50 duties only
    "minimal",
    "insufficient_information",  # the description does not allow a decision
]


class Profile(BaseModel):
    """Facts about the user's situation, extracted from the question."""

    role: Role = Field(
        description="The user's role under the AI Act, if stated or clearly implied."
    )
    system_description: str | None = Field(
        max_length=500,
        description="What the AI system does, in the user's words. Null if no system is described.",
    )
    annual_turnover_eur: float | None = Field(
        description="Total worldwide annual turnover in euros, if stated. Null otherwise."
    )
    is_sme: bool | None = Field(description="Whether the company is an SME, if stated.")


class Analysis(BaseModel):
    """Output of the `analyze` node."""

    intent: Literal["out_of_scope", "simple", "complex"] = Field(
        description=(
            "out_of_scope: not about the EU AI Act. "
            "simple: one lookup in the Act answers it. "
            "complex: needs classification, dates, fines or several lookups."
        )
    )
    language: Literal["en", "hu"]
    profile: Profile


# --- Plan steps: one model per tool, so each step's arguments are checked. ---


class RagSearchStep(BaseModel):
    tool: Literal["rag_search"]
    query: str = Field(max_length=200, description="A focused search query for the AI Act text.")
    purpose: str = Field(max_length=200)


class ClassifyRiskStep(BaseModel):
    tool: Literal["classify_risk"]
    description: str = Field(max_length=500, description="The AI system and how it is used.")
    role: Role
    purpose: str = Field(max_length=200)


class GetDeadlineStep(BaseModel):
    tool: Literal["get_deadline"]
    category: RiskCategory | Literal["general_purpose_ai", "from_classification"] = Field(
        description="Which rules apply when. Use from_classification after a classify_risk step."
    )
    purpose: str = Field(max_length=200)


class CalculateFineStep(BaseModel):
    tool: Literal["calculate_fine"]
    violation: Literal[
        "prohibited_practice", "other_obligation", "incorrect_information", "from_classification"
    ]
    purpose: str = Field(max_length=200)


Step = Annotated[
    RagSearchStep | ClassifyRiskStep | GetDeadlineStep | CalculateFineStep,
    Field(discriminator="tool"),
]


class Plan(BaseModel):
    """Output of the `plan` node."""

    steps: list[Step] = Field(min_length=1, max_length=6)
