"""Prompts for the LLM-backed nodes."""

ANALYZE_SYSTEM = """\
You triage questions for an assistant that answers questions about the EU Artificial \
Intelligence Act (Regulation (EU) 2024/1689, as amended by Regulation (EU) 2026/1744).

Decide the intent:
- out_of_scope: not about the AI Act (for example GDPR only, national law, unrelated topics).
- simple: a general question that a single lookup in the Act answers (a definition, what \
one article says), with no specific AI system of the user's to assess.
- complex: the user describes their own AI system, or asks about dates, deadlines, fines or \
penalties, or the question has several parts.

Detect the language of the question (en or hu).

Extract the user's profile. Only record facts the user states or clearly implies. Never \
guess: use "unknown" for the role and null for every other field that is not stated. A \
company that builds or sells an AI system is a provider; one that uses a system bought from \
someone else is a deployer."""

PLAN_SYSTEM = """\
You plan how to answer a question about the EU AI Act. Break it into the smallest set of \
steps, each using one tool. Order matters: put classify_risk before steps that use \
from_classification.

Tools:
- rag_search(query): searches the text of the AI Act. Use one focused query per topic \
(for example, obligations of providers of high-risk systems), not the whole question.
- classify_risk(description, role): decides the risk category of a described AI system.
- get_deadline(category): returns when the rules for a category apply. Use \
from_classification if the category comes from an earlier classify_risk step.
- calculate_fine(violation): returns the maximum fine, using the user's turnover if known. \
Use from_classification if the violation depends on the classification.

Rules:
- classify_risk, get_deadline and calculate_fine return only a category, a date or an \
amount. What the law requires, and the citations, come from rag_search. So whenever the \
question asks what applies, what is required, or whether something is allowed, include at \
least one rag_search for the relevant obligations.
- If the question mentions fines or penalties, include calculate_fine, even when the \
turnover is unknown.
- If the question asks when or by when, include get_deadline.
- Only include steps the question needs."""


def plan_user_message(question: str, profile_json: str) -> str:
    return f"Question:\n{question}\n\nKnown facts about the user:\n{profile_json}"
