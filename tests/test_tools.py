"""Deterministic tools: values checked against the corpus text and against worked examples."""

from datetime import date
from pathlib import Path

import pytest

from aiact.corpus.download import read_raw
from aiact.corpus.parse import parse
from aiact.corpus.sources import AI_ACT_EN
from aiact.tools import deadlines, fines

RAW_DIR = Path(__file__).parents[1] / "data" / "raw"


def _norm(text: str) -> str:
    return " ".join(text.split())


@pytest.fixture(scope="module")
def provision_text():
    """Whole text of each article/annex, and of each paragraph: {("article", "99", "4"): ...}."""
    texts: dict[tuple[str, str, str], str] = {}
    for p in parse(read_raw(RAW_DIR, AI_ACT_EN)):
        texts[(p.kind, p.number, p.part or "")] = _norm(p.text)
        whole = (p.kind, p.number, "")
        texts[whole] = _norm(texts.get(whole, "") + " " + p.text)
    return texts


def test_every_deadline_quote_is_in_its_source(provision_text):
    items = [r for rules in deadlines.SCHEDULE.values() for r in rules]
    items += [t for ts in deadlines.TRANSITIONS.values() for t in ts]
    for item in items:
        assert _norm(item.quote) in provision_text[item.source], item.quote


def test_every_fine_quote_is_in_article_99(provision_text):
    for tier in fines.TIERS.values():
        assert _norm(tier.quote) in provision_text[("article", "99", tier.paragraph)]
    assert fines.SME_QUOTE in provision_text[("article", "99", "6")]
    assert fines.SMC_QUOTE in provision_text[("article", "99", "6a")]


def test_dates_in_rules_appear_in_their_quotes():
    """The date in the table is the date in the quoted text, not just any date."""
    for rules in deadlines.SCHEDULE.values():
        for r in rules:
            assert f"{r.applies_from:%-d %B %Y}" in r.quote, r


@pytest.mark.parametrize(
    "violation, turnover, sme, smc, expected",
    [
        ("other_obligation", 2e9, False, False, 60_000_000),  # dev-02: 3% of 2bn > 15M
        ("other_obligation", 20e6, True, False, 600_000),  # dev-08: SME, lower of 15M and 3%
        ("other_obligation", 800e6, False, False, 24_000_000),  # test-02
        ("incorrect_information", 1e9, False, False, 10_000_000),  # test-06: 1% of 1bn
        ("prohibited_practice", 100e6, False, False, 35_000_000),  # 7% = 7M < 35M
        ("prohibited_practice", 100e6, False, True, 35_000_000),  # SMC: 99(6a) excludes para 3
        ("other_obligation", 100e6, False, True, 3_000_000),  # SMC: lower for para 4
        ("prohibited_practice", 100e6, True, False, 7_000_000),  # SME: lower for all tiers
    ],
)
def test_max_fine(violation, turnover, sme, smc, expected):
    assert fines.max_fine(violation, turnover, sme, smc)["max_fine_eur"] == expected


def test_fine_without_turnover_gives_the_formula():
    result = fines.calculate_fine("prohibited_practice", fetch_sources=False)
    assert result.data["results"][0]["max_fine_eur"] is None
    assert "EUR 35,000,000 or 7%" in result.summary


def test_deadline_relative_to_today(monkeypatch):
    monkeypatch.setattr(deadlines, "current_date", lambda: date(2026, 12, 4))
    result = deadlines.get_deadline("high_risk_annex_iii", fetch_sources=False)
    assert "applies from 2 December 2027 (in 363 days)" in result.summary
    result = deadlines.get_deadline("prohibited", fetch_sources=False)
    assert "applies since 2 February 2025" in result.summary
    assert "applies since 2 December 2026" in result.summary  # new prohibitions


def test_unknown_inputs_are_errors_not_exceptions():
    assert deadlines.get_deadline("nonsense", fetch_sources=False).error
    assert fines.calculate_fine("nonsense", fetch_sources=False).error


def _checklist(**kwargs):
    from aiact.tools.classify import RiskChecklist

    base = dict(
        enough_information=True,
        prohibited_practice="none",
        prohibited_exception_applies=False,
        annex_i_safety_component=False,
        annex_iii_area="none",
        article_6_3_exception="none",
        profiling=False,
        interacts_with_people=False,
        generates_synthetic_content=False,
        emotion_or_biometric_categorisation=False,
        deep_fake=False,
        explanation="",
    )
    return RiskChecklist(**(base | kwargs))


@pytest.mark.parametrize(
    "facts, category",
    [
        ({"enough_information": False}, "insufficient_information"),
        # a concrete finding outweighs the model's hedging
        ({"enough_information": False, "interacts_with_people": True}, "transparency"),
        ({"prohibited_practice": "emotion_recognition_at_work_or_school"}, "prohibited"),
        (
            {
                "prohibited_practice": "emotion_recognition_at_work_or_school",
                "prohibited_exception_applies": True,
            },
            "minimal",
        ),
        ({"annex_i_safety_component": True}, "high_risk_annex_i"),
        ({"annex_iii_area": "employment_and_workers"}, "high_risk_annex_iii"),
        # Article 6(3) exception: not high-risk ...
        (
            {
                "annex_iii_area": "employment_and_workers",
                "article_6_3_exception": "narrow_procedural_task",
            },
            "minimal",
        ),
        # ... unless the system profiles people (Article 6(3), last subparagraph)
        (
            {
                "annex_iii_area": "employment_and_workers",
                "article_6_3_exception": "narrow_procedural_task",
                "profiling": True,
            },
            "high_risk_annex_iii",
        ),
        ({"interacts_with_people": True}, "transparency"),
        (
            {
                "prohibited_practice": "emotion_recognition_at_work_or_school",
                "annex_iii_area": "biometrics",
            },
            "prohibited",
        ),  # order matters
    ],
)
def test_classification_decision_order(facts, category):
    from aiact.tools.classify import decide

    assert decide(_checklist(**facts))[0] == category


def test_deadline_overview_lists_every_category(monkeypatch):
    monkeypatch.setattr(deadlines, "current_date", lambda: date(2026, 12, 4))
    result = deadlines.get_deadline("all", fetch_sources=False)
    assert not result.error
    for d in (
        "2 February 2025",
        "2 August 2025",
        "2 August 2026",
        "2 December 2027",
        "2 August 2028",
    ):
        assert d in result.summary
