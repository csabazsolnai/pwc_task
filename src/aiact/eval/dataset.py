"""Loading the evaluation question sets (eval/*.yaml)."""

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

EVAL_DIR = Path("eval")
SETS = {
    "dev": EVAL_DIR / "dev_set.yaml",
    "test": EVAL_DIR / "test_set.yaml",
    "retrieval": EVAL_DIR / "retrieval_set.yaml",  # search queries with expected provisions
}

ArticleKey = tuple[str, str]  # ("article", "99") or ("annex", "III")


class Fact(BaseModel):
    kind: Literal["text", "date", "amount"]
    value: Any  # str, list of alternatives, or a number


class Expected(BaseModel):
    intent: list[str] = Field(default_factory=list)
    risk_category: str | None = None
    articles: list[str] = Field(default_factory=list)  # the final answer should cite these
    retrieval: list[str] = Field(default_factory=list)  # search must find these
    facts: list[Fact] = Field(default_factory=list)
    must_not: list[Fact] = Field(default_factory=list)


class Question(BaseModel):
    id: str
    type: str = "retrieval"
    language: str = "en"
    question: str
    expected: Expected
    reference: str = ""
    notes: str = ""

    @property
    def text(self) -> str:
        return " ".join(self.question.split())


def parse_ref(ref: str) -> ArticleKey:
    """'Article 99' -> ('article', '99'); 'Annex III' -> ('annex', 'III')."""
    m = re.fullmatch(r"(Article|Annex)\s+(\w+)", ref.strip())
    if not m:
        raise ValueError(f"unexpected reference {ref!r}")
    return m.group(1).lower(), m.group(2)


def load_set(name_or_path: str) -> tuple[str, list[Question]]:
    """Load a question set by name ('dev', 'test') or path; returns (name, questions)."""
    path = SETS.get(name_or_path, Path(name_or_path))
    name = name_or_path if name_or_path in SETS else path.stem
    questions = [Question.model_validate(q) for q in yaml.safe_load(path.read_text())]
    return name, questions
