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
