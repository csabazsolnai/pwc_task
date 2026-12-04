"""classify_risk: the risk category of a described AI system.

The LLM does not pick a category. It fills a factual checklist against the text of the
relevant provisions (Article 5(1), Article 6, Annex III, Article 50), which is put into
its prompt, and code applies the legal decision order:

    not enough information          -> insufficient_information
    an Article 5 practice, no exception -> prohibited
    safety component under Annex I  -> high_risk_annex_i
    an Annex III use case           -> high_risk_annex_iii, unless an Article 6(3)
                                       exception applies and there is no profiling
    an Article 50 trigger           -> transparency
    otherwise                       -> minimal

Splitting the judgement (facts, by the LLM) from the rule (code) makes errors traceable:
the checklist shows which fact was misjudged.
"""

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field

from aiact.index import store
from aiact.llm import LLM, LLMOutputTruncated
from aiact.tools.base import ToolResult, fetch_provisions

ANNEX_III_AREAS = {
    "1": "biometrics",
    "2": "critical infrastructure",
    "3": "education and vocational training",
    "4": "employment, workers' management and access to self-employment",
    "5": "access to essential private and public services and benefits",
    "6": "law enforcement",
    "7": "migration, asylum and border control",
    "8": "administration of justice and democratic processes",
}

# Options are named by meaning, not by letter: with letters ("a", "f") the model mostly
# picked the first option. The code maps them back to the legal points.
PROHIBITED = {
    "manipulative_or_deceptive_techniques": "a",
    "exploiting_vulnerabilities": "b",
    "intimate_images_without_consent": "ba",
    "child_sexual_abuse_material": "bb",
    "social_scoring": "c",
    "crime_prediction_by_profiling": "d",
    "untargeted_facial_image_scraping": "e",
    "emotion_recognition_at_work_or_school": "f",
    "biometric_categorisation_of_sensitive_traits": "g",
    "realtime_remote_biometric_identification_by_police": "h",
}
ANNEX_III = {
    "biometrics": "1",
    "critical_infrastructure": "2",
    "education": "3",
    "employment_and_workers": "4",
    "essential_services_credit_insurance_benefits": "5",
    "law_enforcement": "6",
    "migration_asylum_border": "7",
    "justice_and_elections": "8",
}
EXCEPTIONS_6_3 = {
    "narrow_procedural_task": "a",
    "improves_completed_human_activity": "b",
    "detects_decision_patterns_without_replacing_review": "c",
    "preparatory_task": "d",
}

TRANSPARENCY_FIELDS = {
    "interacts_with_people": "Article 50(1)",
    "generates_synthetic_content": "Article 50(2)",
    "emotion_or_biometric_categorisation": "Article 50(3)",
    "deep_fake": "Article 50(4)",
}


class RiskChecklist(BaseModel):
    """Facts about the system, judged against the provisions in the prompt.

    Field order matters: the model writes the JSON from left to right, so the reasoning
    comes first and the overall judgement on missing information comes last. With
    `enough_information` first, the model committed to "not enough" before reasoning
    and classified every system as insufficient_information (see docs/decisions.md).
    """

    explanation: str = Field(
        max_length=600,
        description="First, two or three sentences: what the system does, and which "
        "provisions it may fall under.",
    )
    prohibited_practice: Literal["none", *PROHIBITED] = Field(  # type: ignore[valid-type]
        description="The Article 5(1) prohibited practice the system falls under, or none."
    )
    prohibited_exception_applies: bool = Field(
        description="True only if that point's own exception applies, e.g. point (f) for "
        "medical or safety reasons."
    )
    annex_i_safety_component: bool = Field(
        description="A safety component of (or itself) a product covered by the Union "
        "harmonisation legislation in Annex I that needs third-party conformity assessment."
    )
    annex_iii_area: Literal["none", *ANNEX_III] = Field(  # type: ignore[valid-type]
        description="The Annex III area whose use case matches the intended purpose, or none. "
        "Note the exceptions inside Annex III, e.g. credit scoring excludes fraud detection."
    )
    article_6_3_exception: Literal["none", *EXCEPTIONS_6_3] = Field(  # type: ignore[valid-type]
        description="If an Annex III use case matches: the Article 6(3) condition that applies, "
        "or none."
    )
    profiling: bool = Field(description="Whether the system profiles natural persons.")
    interacts_with_people: bool = Field(
        description="Article 50(1): people converse with the system itself, e.g. a chatbot or "
        "voice assistant. A tool that staff use to process data or documents is not this."
    )
    generates_synthetic_content: bool = Field(
        description="Article 50(2): generates synthetic audio, image, video or text content."
    )
    emotion_or_biometric_categorisation: bool = Field(
        description="Article 50(3): an emotion recognition or biometric categorisation system."
    )
    deep_fake: bool = Field(
        description="Article 50(4): generates or manipulates image, audio or video content "
        "resembling real people, objects or events (deep fake)."
    )
    enough_information: bool = Field(
        description="Last: false only if the description does not say what the system does "
        "at all (e.g. 'our AI tool'), so none of the checks above could really be made."
    )


SYSTEM = """\
You assess an AI system under the EU AI Act. Judge the facts in the checklist strictly \
against the provisions below; do not guess facts the description does not give. Set \
enough_information to false only if the description does not say what the system does.

{provisions}"""


@lru_cache
def _provision_text() -> str:
    """Article 5(1), Article 6(1)-(3), Annex III and Article 50(1)-(4), as one block."""
    wanted = [
        ("article", "5", {"1"}),
        ("article", "6", {"1", "1a", "1b", "2", "3"}),
        ("annex", "III", set()),
        ("article", "50", {"1", "2", "3", "4"}),
    ]
    blocks = []
    with store.connect() as conn:
        for kind, number, parts in wanted:
            chunks = [c for c in store.lookup(conn, kind, number) if not parts or c.part in parts]
            seen_refs: set[str] = set()
            lines = []
            for c in chunks:
                text = c.text
                if c.ref in seen_refs and c.points:  # drop the repeated opening line
                    text = "\n".join(text.splitlines()[1:])
                seen_refs.add(c.ref)
                lines.append(text)
            title = chunks[0].title if chunks else ""
            name = "Article" if kind == "article" else "Annex"
            blocks.append(f"### {name} {number} — {title}\n" + "\n".join(lines))
    return "\n\n".join(blocks)


def decide(c: RiskChecklist) -> tuple[str, list[str], list[tuple[str, str, list[str]]]]:
    """Category, reasons and the provisions behind them, from the checklist (pure code).

    "Not enough information" only decides when nothing was found: the model tends to
    hedge even when it has identified a concrete ground (seen in development).
    """
    point = PROHIBITED.get(c.prohibited_practice)
    area = ANNEX_III.get(c.annex_iii_area)
    exception = EXCEPTIONS_6_3.get(c.article_6_3_exception)
    found_something = (
        point is not None
        or c.annex_i_safety_component
        or area is not None
        or any(getattr(c, name) for name in TRANSPARENCY_FIELDS)
    )
    if not c.enough_information and not found_something:
        return "insufficient_information", ["The description is not specific enough."], []
    if point and not c.prohibited_exception_applies:
        return (
            "prohibited",
            # The specific point is not stated: in development the model recognised that a
            # practice was prohibited much more reliably than which point applied. The
            # answering model reads Article 5 itself (it is in the evidence).
            ["A prohibited AI practice under Article 5(1) (see the text of Article 5)."],
            [("article", "5", ["1"])],
        )
    if c.annex_i_safety_component:
        return (
            "high_risk_annex_i",
            ["Safety component of a product under Annex I legislation (Article 6(1))."],
            [("article", "6", ["1"])],
        )
    reasons: list[str] = []
    if area:
        area_name = ANNEX_III_AREAS[area]
        if exception is None or c.profiling:
            why = " (profiling is always high-risk)" if c.profiling else ""
            return (
                "high_risk_annex_iii",
                [f"Annex III, point {area} ({area_name}), Article 6(2){why}."],
                [("annex", "III", [f"point {area}"]), ("article", "6", ["2", "3"])],
            )
        reasons.append(
            f"Annex III, point {area} ({area_name}) matches, but the Article 6(3)"
            f"({exception}) exception applies and there is no profiling: not "
            "high-risk. The provider must document this assessment (Article 6(4)) and register "
            "the system (Article 49(2))."
        )
    triggers = [f"{name} ({ref})" for name, ref in TRANSPARENCY_FIELDS.items() if getattr(c, name)]
    if triggers:
        return (
            "transparency",
            reasons + [f"Transparency obligations (Article 50): {', '.join(triggers)}."],
            [("article", "50", [])] + ([("article", "6", ["3"])] if reasons else []),
        )
    return (
        "minimal",
        reasons + ["No prohibited practice, high-risk use case or transparency trigger."],
        [("article", "6", ["3"])] if reasons else [],
    )


FINE_TIER = {
    "prohibited": "prohibited_practice",
    "high_risk_annex_i": "other_obligation",
    "high_risk_annex_iii": "other_obligation",
    "transparency": "other_obligation",
    "insufficient_information": "all",
    "minimal": None,
}


def classify_risk(
    description: str, role: str = "unknown", llm: LLM | None = None, fetch_sources: bool = True
) -> ToolResult:
    args = {"description": description, "role": role}
    try:
        checklist = (
            (llm or LLM())
            .structured(
                SYSTEM.format(provisions=_provision_text()),
                f"AI system: {description}\nRole of the user: {role}",
                RiskChecklist,
                max_tokens=700,
            )
            .value
        )
    except LLMOutputTruncated as error:
        return ToolResult("classify_risk", args, "", error=str(error))

    category, reasons, sources = decide(checklist)
    summary = [f"Risk category: {category}.", *reasons, f"Reasoning: {checklist.explanation}"]
    return ToolResult(
        "classify_risk",
        args,
        "\n".join(summary),
        data={
            "category": category,
            "reasons": reasons,
            "checklist": checklist.model_dump(),
            "fine_tier": FINE_TIER[category],
            "deadline_category": category,
        },
        evidence=fetch_provisions(sources, f"classify_risk({category})")
        if fetch_sources and sources
        else [],
    )
