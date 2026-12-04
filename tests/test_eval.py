import pytest

from aiact.eval.dataset import load_set, parse_ref
from aiact.eval.retrieval import score_planner_mode, score_question_mode
from aiact.index.store import StoredChunk
from aiact.rag.retrieve import Hit

TOOL_PROVIDED = {"Article 99", "Article 101", "Article 113"}


@pytest.mark.parametrize("name", ["dev", "test"])
def test_sets_load_and_labels_are_consistent(name):
    _, questions = load_set(name)
    assert len(questions) == 15
    assert len({q.id for q in questions}) == 15
    for q in questions:
        for ref in q.expected.articles + q.expected.retrieval:
            parse_ref(ref)
        assert set(q.expected.retrieval) <= set(q.expected.articles), q.id
        assert not set(q.expected.retrieval) & TOOL_PROVIDED, q.id


def _hit(kind: str, number: str) -> Hit:
    ref = f"{kind.title()} {number}"
    return Hit(StoredChunk(ref, 0, ref, kind, number, None, None, "", None, False, "", ""), 0.0)


def test_question_mode_scores():
    hits = [_hit("article", "50"), _hit("article", "3"), _hit("annex", "III")]
    s = score_question_mode(hits, {("article", "3"), ("article", "16")})
    assert (s.hit, s.recall, s.rr) == (1.0, 0.5, 0.5)


def test_planner_mode_takes_union_of_queries():
    s = score_planner_mode(
        [[_hit("article", "26")], [_hit("annex", "III")]], {("article", "26"), ("annex", "III")}
    )
    assert s.recall == 1.0
