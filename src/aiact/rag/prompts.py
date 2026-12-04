"""Prompts and output schemas of the RAG subgraph."""

from pydantic import BaseModel, Field

GRADE_SYSTEM = """\
You check search results for a question about the EU AI Act. For each numbered passage, \
decide whether it is relevant: it states a rule, definition, condition or exception that \
helps answer the query. Passages that only mention the same words are not relevant. Then \
decide whether the relevant passages together are sufficient to answer the query."""

REWRITE_SYSTEM = """\
A search of the EU AI Act did not find what the query needs. Write one new search query \
for the same information, using the wording the Act itself would use (for example \
"deployer", "high-risk AI system", "placing on the market", "shall apply from"). Keep it \
short and do not repeat the earlier queries."""


class Grade(BaseModel):
    relevant: list[int] = Field(
        max_length=10, description="Numbers of the relevant passages, e.g. [1, 3]."
    )
    sufficient: bool = Field(description="Whether the relevant passages answer the query.")


class Rewrite(BaseModel):
    query: str = Field(max_length=200)


def grade_user_message(query: str, candidates: list[tuple[str, str]]) -> str:
    """candidates: (heading, text) of each search hit; long texts are shortened."""
    blocks = [
        f"[{i}] {heading}\n{text[:800]}{' ...' if len(text) > 800 else ''}"
        for i, (heading, text) in enumerate(candidates, 1)
    ]
    return f"Query: {query}\n\nPassages:\n\n" + "\n\n".join(blocks)


def rewrite_user_message(query: str, tried: list[str], seen_titles: list[str]) -> str:
    return (
        f"Information needed: {query}\n\n"
        f"Queries already tried: {'; '.join(tried)}\n\n"
        f"They found only: {'; '.join(seen_titles) or 'nothing relevant'}"
    )
