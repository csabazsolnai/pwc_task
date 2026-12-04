"""calculate_fine: the maximum administrative fine under Article 99.

Plain code: the LLM chooses the tier (or it follows from the risk classification); the
arithmetic and the "whichever is higher/lower" rules are applied here. Every tier quotes
its source text; tests/test_tools.py checks the quotes against the corpus.

- Article 99(3) prohibited practices: EUR 35M or 7% of worldwide turnover
- Article 99(4) other operator obligations: EUR 15M or 3%
- Article 99(5) incorrect or misleading information: EUR 7.5M or 1%
- Undertakings: whichever is higher. SMEs (99(6)): whichever is lower, all tiers.
  SMCs (99(6a), added by Regulation (EU) 2026/1744): whichever is lower, tiers 4 and 5 only.
"""

from dataclasses import dataclass

from aiact.tools.base import ToolResult, fetch_provisions


@dataclass(frozen=True)
class Tier:
    paragraph: str
    fixed_eur: int
    percent: float
    covers: str
    quote: str


TIERS: dict[str, Tier] = {
    "prohibited_practice": Tier(
        "3",
        35_000_000,
        7.0,
        "non-compliance with the prohibited AI practices (Article 5)",
        "shall be subject to administrative fines of up to EUR 35 000 000 or, if the offender "
        "is an undertaking, up to 7 % of its total worldwide annual turnover",
    ),
    "other_obligation": Tier(
        "4",
        15_000_000,
        3.0,
        "non-compliance with obligations of providers, deployers, importers, distributors, "
        "authorised representatives and notified bodies, including the transparency "
        "obligations of Article 50",
        "shall be subject to administrative fines of up to EUR 15 000 000 or, if the offender "
        "is an undertaking, up to 3 % of its total worldwide annual turnover",
    ),
    "incorrect_information": Tier(
        "5",
        7_500_000,
        1.0,
        "supplying incorrect, incomplete or misleading information to notified bodies or "
        "national competent authorities",
        "shall be subject to administrative fines of up to EUR 7 500 000 or, if the offender "
        "is an undertaking, up to 1 % of its total worldwide annual turnover",
    ),
}
SME_QUOTE = "whichever thereof is lower"
SMC_QUOTE = "In the case of SMCs, each fine referred to in paragraphs 4 and 5"


def _eur(amount: float) -> str:
    return f"EUR {amount:,.0f}"


def max_fine(
    violation: str, turnover_eur: float | None, sme: bool = False, smc: bool = False
) -> dict:
    """The cap for one tier. Returns amount (None if it cannot be computed) and the rule."""
    tier = TIERS[violation]
    lower = sme or (smc and violation != "prohibited_practice")
    rule = "whichever is lower" if lower else "whichever is higher"
    basis = "SME, Article 99(6)" if sme else ("SMC, Article 99(6a)" if lower else "Article 99")
    formula = (
        f"up to {_eur(tier.fixed_eur)} or {tier.percent:g}% of total worldwide annual turnover "
        f"for the preceding financial year, {rule} ({basis})"
    )
    if turnover_eur is None:
        amount = None  # depends on the turnover either way
        note = "turnover unknown: the cap depends on it"
        if not lower:
            note += f"; at least {_eur(tier.fixed_eur)}"
    else:
        share = turnover_eur * tier.percent / 100
        amount = min(tier.fixed_eur, share) if lower else max(tier.fixed_eur, share)
        note = f"{tier.percent:g}% of {_eur(turnover_eur)} = {_eur(share)}"
    return {
        "violation": violation,
        "article": f"Article 99({tier.paragraph})",
        "covers": tier.covers,
        "formula": formula,
        "max_fine_eur": amount,
        "note": note,
    }


def calculate_fine(
    violation: str,
    turnover_eur: float | None = None,
    sme: bool | None = None,
    smc: bool | None = None,
    fetch_sources: bool = True,
) -> ToolResult:
    args = {"violation": violation, "turnover_eur": turnover_eur, "sme": sme, "smc": smc}
    violations = list(TIERS) if violation == "all" else [violation]
    if any(v not in TIERS for v in violations):
        return ToolResult("calculate_fine", args, "", error=f"unknown violation {violation!r}")
    results = [max_fine(v, turnover_eur, bool(sme), bool(smc)) for v in violations]
    lines = []
    for r in results:
        amount = f" = maximum {_eur(r['max_fine_eur'])}" if r["max_fine_eur"] is not None else ""
        lines.append(f"- {r['article']} ({r['covers']}): {r['formula']}; {r['note']}{amount}.")
    lines.append(
        "Member States set the actual penalties within these caps (Article 99(1)); these are "
        "maximum amounts, not the expected fine."
    )
    parts = sorted({TIERS[v].paragraph for v in violations} | ({"6"} if sme else set()))
    if smc:
        parts = sorted(set(parts) | {"6a"})
    return ToolResult(
        "calculate_fine",
        args,
        "\n".join(lines),
        data={"results": results},
        evidence=fetch_provisions([("article", "99", parts)], f"calculate_fine({violation})")
        if fetch_sources
        else [],
    )
