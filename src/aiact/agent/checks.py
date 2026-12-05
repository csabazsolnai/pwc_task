"""Rule-based checks of a draft answer (the code part of the `verify` node).

A model checking its own answer misses things, so these are checked by code first:
- every citation [n] refers to an existing source;
- every article or annex the answer names is among the sources, or named in their text
  (no provisions recalled from memory);
- every euro amount in the answer appears in a tool result or a source.
"""

import re

from aiact.rag.evidence import Passage

_CITATION = re.compile(r"\[(\d+)\]")
_PROVISION = re.compile(r"\b(Article|Annex)\s+(\d+[a-z]?|[IVXL]+)\b")
# Thousands separators may be spaces (incl. no-break spaces), commas or dots, but not line
# breaks: "EUR 7 500 000" followed by a list item "4." on the next line is one amount.
_AMOUNT = re.compile(
    r"(?:EUR|€)[ \u00a0]*(\d[\d \u00a0.,]*\d|\d)[ \u00a0]*(million|billion|m\b|bn\b)?",
    re.IGNORECASE,
)


def amounts(text: str) -> set[int]:
    """Euro amounts in a text, as integers: 'EUR 15 000 000', '€60 million', 'EUR 7.5m'."""
    found = set()
    for number, scale in _AMOUNT.findall(text):
        digits = number.replace(" ", "").replace(" ", "")
        if scale:
            value = float(digits.replace(",", "")) * (
                1_000_000_000 if scale.lower() in ("billion", "bn") else 1_000_000
            )
        else:
            value = float(digits.replace(",", "").replace(".", ""))
        found.add(round(value))
    return found


def provisions(text: str) -> set[tuple[str, str]]:
    return {(kind.lower(), number) for kind, number in _PROVISION.findall(text)}


def check_answer(answer: str, evidence: list[Passage], tool_text: str) -> list[str]:
    """Problems found in the draft; empty if none."""
    problems = []
    cited = {int(n) for n in _CITATION.findall(answer)}
    bad = sorted(n for n in cited if not 1 <= n <= len(evidence))
    if bad:
        problems.append(f"Citations {bad} do not refer to any source (there are {len(evidence)}).")
    if evidence and not cited:
        problems.append("The answer cites no sources.")
    # A provision is grounded if it is a source, or named inside one: Annex III is titled
    # "High-risk AI systems referred to in Article 6(2)", so citing Article 6 from it is fine.
    known = {p.key for p in evidence} | provisions("\n".join(p.text for p in evidence))
    unknown = sorted(f"{k.title()} {n}" for k, n in provisions(answer) - known)
    if unknown:
        problems.append(
            f"The answer names {', '.join(unknown)}, which is not among the sources; "
            "only cite provisions from the sources."
        )
    grounded = amounts(tool_text) | amounts("\n".join(p.text for p in evidence))
    ungrounded = sorted(amounts(answer) - grounded)
    if ungrounded:
        problems.append(
            "Amounts not found in the tool results or sources: "
            + ", ".join(f"EUR {a:,}" for a in ungrounded)
        )
    return problems
