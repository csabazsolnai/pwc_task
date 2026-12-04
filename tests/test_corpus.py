"""Tests against the committed corpus snapshot in data/raw/."""

from pathlib import Path

import pytest

from aiact.corpus.download import count_structure, read_raw
from aiact.corpus.parse import parse
from aiact.corpus.sources import AI_ACT_EN

RAW_DIR = Path(__file__).parents[1] / "data" / "raw"


@pytest.fixture(scope="module")
def raw() -> bytes:
    return read_raw(RAW_DIR, AI_ACT_EN)


@pytest.fixture(scope="module")
def provisions(raw):
    return {p.ref: p for p in parse(raw)}


def test_structure_counts(raw):
    assert count_structure(raw) == (AI_ACT_EN.expected_articles, AI_ACT_EN.expected_annexes)


def test_every_article_and_annex_is_parsed(provisions):
    numbers = {(p.kind, p.number) for p in provisions.values()}
    assert sum(k == "article" for k, _ in numbers) == AI_ACT_EN.expected_articles
    assert sum(k == "annex" for k, _ in numbers) == AI_ACT_EN.expected_annexes


@pytest.mark.parametrize(
    "ref, amended",
    [
        ("Article 4(1)", True),  # AI literacy duty softened
        ("Article 5(1)", True),  # new prohibited practices (ba), (bb)
        ("Article 6(1a)", True),  # inserted
        ("Article 99(6a)", True),  # SMC fines, inserted
        ("Article 113", True),  # new application dates
        ("Article 6(1)", False),
        ("Article 6(2)", False),
        ("Article 99(3)", False),
    ],
)
def test_amendment_flags(provisions, ref, amended):
    assert provisions[ref].amended is amended


def test_text_and_metadata(provisions):
    p = provisions["Article 99(3)"]
    assert "EUR 35 000 000" in p.text and "7 %" in p.text
    assert p.title == "Penalties"
    assert provisions["Article 6(1)"].chapter.startswith("CHAPTER III")
    assert "▼" not in provisions["Article 5(1)"].text  # amendment markers stripped


def test_annex_points_keep_their_introduction(provisions):
    point = provisions["Annex III, point 4"]
    assert point.text.startswith("High-risk AI systems pursuant to Article 6(2)")
    assert "recruitment or selection of natural persons" in point.text


def test_no_text_is_lost(raw, provisions):
    """Every word of every article and annex body ends up in some provision."""
    from lxml import html

    from aiact.corpus.parse import _text

    root = html.fromstring(raw)
    source_words = 0
    for el in root.xpath("//div[starts-with(@id,'art_') or starts-with(@id,'anx_')]"):
        if "." not in el.get("id"):
            headings = el.xpath(
                "./p[contains(@class,'title-')]|./div[contains(@class,'eli-title')]"
            )
            source_words += len(_text(el).split()) - sum(len(_text(h).split()) for h in headings)
    parsed_words = sum(len(p.text.split()) for p in provisions.values())
    # Parsed text may be slightly longer: short annex introductions are repeated per point.
    assert 0 <= parsed_words - source_words < 0.02 * source_words


def test_references_are_unique(raw):
    refs = [p.ref for p in parse(raw)]
    assert len(refs) == len(set(refs))


def test_lists_keep_their_structure(provisions):
    lines = provisions["Article 113"].text.splitlines()
    assert any(line.startswith("(c) Chapter III, Sections 1, 2, and 3") for line in lines)
    assert any(line.startswith("  (i) 2 December 2027") for line in lines)  # nested, indented


def test_annex_sections(provisions):
    assert "Annex VIII, Section A" in provisions
    assert "Annex III, point 4" in provisions


def test_chunks_split_long_provisions_along_their_items(raw):
    from aiact.corpus.chunk import approx_tokens, chunk

    chunks = chunk(parse(raw))
    assert len({c.id for c in chunks}) == len(chunks)
    definitions = [c for c in chunks if c.ref == "Article 3"]
    assert len(definitions) > 5
    assert all(c.text.startswith("For the purposes of this Regulation") for c in definitions)
    assert definitions[0].points.startswith("points (1)–")
    assert all(approx_tokens(c.text) < 900 for c in chunks)
