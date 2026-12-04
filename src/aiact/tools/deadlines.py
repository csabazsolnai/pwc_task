"""get_deadline: when the rules for a category apply, as amended by Regulation (EU) 2026/1744.

A table in code, not an LLM: dates must be exact. Every entry cites its provision and
quotes the text it relies on; tests/test_tools.py checks each quote against the corpus,
so a wrong date in this table fails the tests.
"""

from dataclasses import dataclass
from datetime import date

from aiact.config import today as current_date
from aiact.tools.base import ToolResult, fetch_provisions


@dataclass(frozen=True)
class Rule:
    applies_from: date
    what: str
    source: tuple[str, str, str]  # (kind, number, part or "")
    quote: str  # verbatim (whitespace-normalised) text of the source provision


@dataclass(frozen=True)
class Transition:
    """A special date for systems or models already on the market."""

    deadline: date
    what: str
    source: tuple[str, str, str]
    quote: str


SCHEDULE: dict[str, list[Rule]] = {
    "prohibited": [
        Rule(
            date(2025, 2, 2),
            "Prohibited AI practices (Article 5) and general provisions incl. AI literacy "
            "(Chapters I and II)",
            ("article", "113", ""),
            "(a) Chapters I and II shall apply from 2 February 2025",
        ),
        Rule(
            date(2026, 12, 2),
            "Prohibitions added by Regulation (EU) 2026/1744: non-consensual intimate imagery and "
            "child sexual abuse material (Article 5(1), points (ba) and (bb), 5(1a), 5(1b))",
            ("article", "113", ""),
            "Article 5(1a) and (1b) which shall apply from 2 December 2026",
        ),
    ],
    "general_purpose_ai": [
        Rule(
            date(2025, 8, 2),
            "Obligations for providers of general-purpose AI models (Chapter V)",
            ("article", "113", ""),
            "Chapter V, Chapter VII and Chapter XII and Article 78 shall apply from 2 August 2025",
        ),
    ],
    "high_risk_annex_iii": [
        Rule(
            date(2027, 12, 2),
            "High-risk requirements and obligations (Chapter III, Sections 1-3) for systems "
            "listed in Annex III",
            ("article", "113", ""),
            "2 December 2027 as regards AI systems classified as high-risk pursuant to "
            "Article 6(2) and Annex III",
        ),
    ],
    "high_risk_annex_i": [
        Rule(
            date(2028, 8, 2),
            "High-risk requirements and obligations (Chapter III, Sections 1-3) for safety "
            "components of products covered by Annex I",
            ("article", "113", ""),
            "2 August 2028 as regards AI systems classified as high-risk pursuant to "
            "Article 6(1) and Annex I",
        ),
    ],
    "transparency": [
        Rule(
            date(2026, 8, 2),
            "Transparency obligations (Article 50), under the general date of application",
            ("article", "113", ""),
            "It shall apply from 2 August 2026.",
        ),
    ],
    "minimal": [
        Rule(
            date(2025, 2, 2),
            "No specific obligations for minimal-risk systems; the AI literacy duty (Article 4) "
            "applies to all providers and deployers",
            ("article", "113", ""),
            "(a) Chapters I and II shall apply from 2 February 2025",
        ),
    ],
}

TRANSITIONS: dict[str, list[Transition]] = {
    "high_risk_annex_iii": [
        Transition(
            date(2030, 8, 2),
            "High-risk systems already on the market before the date of application are covered "
            "only if their design changes significantly from that date; systems intended for "
            "use by public authorities must comply by 2 August 2030 in any case (Article 111(2))",
            ("article", "111", "2"),
            "only if, as from that date, those systems are subject to significant changes in "
            "their designs",
        ),
    ],
    "high_risk_annex_i": [
        Transition(
            date(2030, 8, 2),
            "Same transition as for Annex III systems (Article 111(2))",
            ("article", "111", "2"),
            "by 2 August 2030",
        ),
    ],
    "general_purpose_ai": [
        Transition(
            date(2027, 8, 2),
            "Models placed on the market before 2 August 2025 must comply by 2 August 2027 "
            "(Article 111(3))",
            ("article", "111", "3"),
            "placed on the market before 2 August 2025 shall take the necessary steps in order "
            "to comply with the obligations laid down in this Regulation by 2 August 2027",
        ),
    ],
    "transparency": [
        Transition(
            date(2026, 12, 2),
            "Systems generating synthetic content placed on the market before 2 August 2026 "
            "must comply with the marking duty (Article 50(2)) by 2 December 2026 "
            "(Article 111(4))",
            ("article", "111", "4"),
            "shall take the necessary steps in order to comply with Article 50(2) by "
            "2 December 2026",
        ),
    ],
}

CATEGORIES = list(SCHEDULE)


def _status(d: date, on: date) -> str:
    days = (d - on).days
    if days <= 0:
        return f"applies since {d:%-d %B %Y}"
    return f"applies from {d:%-d %B %Y} (in {days} days)"


def get_deadline(
    category: str, fetch_sources: bool = True, planned_date: date | None = None
) -> ToolResult:
    """`planned_date`: e.g. a launch date; the result says whether it is before the rules apply."""
    args = {"category": category} | (
        {"planned_date": planned_date.isoformat()} if planned_date else {}
    )
    if category == "all":  # overview, e.g. for "when do the rules apply?" without a system
        parts = [get_deadline(c, fetch_sources=False, planned_date=planned_date) for c in SCHEDULE]
        return ToolResult(
            "get_deadline",
            args,
            "All application dates:\n" + "\n".join(r.summary for r in parts),
            data={"categories": [r.data for r in parts]},
            evidence=fetch_provisions(
                [("article", "113", []), ("article", "111", [])], "get_deadline(all)"
            )
            if fetch_sources
            else [],
        )
    if category not in SCHEDULE:
        if category == "insufficient_information":
            return ToolResult(
                "get_deadline",
                args,
                "The application date depends on the risk category, which could not be "
                "determined. Main dates: prohibitions 2 February 2025; general-purpose AI "
                "models 2 August 2025; transparency 2 August 2026; high-risk (Annex III) "
                "2 December 2027; high-risk (Annex I products) 2 August 2028 (Article 113).",
                data={"category": category},
                evidence=fetch_provisions([("article", "113", [])], "get_deadline")
                if fetch_sources
                else [],
            )
        return ToolResult("get_deadline", args, "", error=f"unknown category {category!r}")

    on = current_date()
    rules, transitions = SCHEDULE[category], TRANSITIONS.get(category, [])
    lines = [f"Category: {category} (as of {on:%-d %B %Y})"]
    for r in rules:
        lines.append(f"- {r.what}: {_status(r.applies_from, on)}. Source: Article 113.")
        if planned_date:
            relation = "BEFORE" if planned_date < r.applies_from else "on or after"
            lines.append(
                f"  The planned date {planned_date:%-d %B %Y} is {relation} this date"
                + (" (see the transition rules below)." if relation == "BEFORE" else ".")
            )
    for t in transitions:
        lines.append(f"- Transition: {t.what}.")
    sources: dict[tuple[str, str], set[str]] = {}
    for item in [*rules, *transitions]:
        kind, number, part = item.source
        sources.setdefault((kind, number), set()).update([part] if part else [])
    return ToolResult(
        "get_deadline",
        args,
        "\n".join(lines),
        data={
            "category": category,
            "today": on.isoformat(),
            "dates": [{"what": r.what, "applies_from": r.applies_from.isoformat()} for r in rules],
            "transitions": [
                {"what": t.what, "deadline": t.deadline.isoformat()} for t in transitions
            ],
        },
        evidence=fetch_provisions(
            [(k, n, sorted(p)) for (k, n), p in sources.items()], f"get_deadline({category})"
        )
        if fetch_sources
        else [],
    )
