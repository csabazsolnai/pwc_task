from aiact.eval.agent import fact_present
from aiact.eval.dataset import Fact


def test_amount_matching_accepts_common_formats():
    fact = Fact(kind="amount", value=60_000_000)
    for answer in ["EUR 60,000,000", "€60 million", "60 million euros", "EUR 60 000 000"]:
        assert fact_present(fact, answer), answer
    assert not fact_present(fact, "EUR 15 million")


def test_date_matching_accepts_common_formats():
    fact = Fact(kind="date", value="2 December 2027")
    for answer in ["from 2 December 2027", "December 2, 2027", "on 2027-12-02"]:
        assert fact_present(fact, answer), answer
    assert not fact_present(fact, "2 August 2026")


def test_text_alternatives():
    fact = Fact(kind="text", value=["six months", "6 months"])
    assert fact_present(fact, "keep logs for at least 6 months")


def test_facts_are_matched_in_the_answer_not_in_the_source_list():
    """Regression: "provider" matched the appended title of Article 50 ("... for providers
    and deployers ..."), although the answer itself never named the provider."""
    from aiact.eval.agent import score
    from aiact.eval.dataset import Expected, Question
    from aiact.rag.evidence import Passage

    article_50 = Passage(
        "Article 50", "article", "50",
        "Transparency obligations for providers and deployers of certain AI systems",
        None, False, ["Article 50(1)"], "text",
    )  # fmt: skip
    question = Question(
        id="q",
        question="Do we have to tell customers that they talk to an AI?",
        expected=Expected(
            articles=["Article 50"],
            facts=[Fact(kind="text", value="provider")],
            must_not=[Fact(kind="text", value="deployers")],
        ),
    )
    state = {"intent": "simple", "answer": "Yes, as a deployer you must [1].",
             "evidence": [article_50]}  # fmt: skip
    result = score(question, state, latency=1.0)
    assert "Article 50 — Transparency obligations for providers" in result.answer
    assert result.facts_found == [False]
    assert result.must_not_found == []
    assert result.cited_recall == 1.0  # the citation [1] still counts
