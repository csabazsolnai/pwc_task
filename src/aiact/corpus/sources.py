"""Pinned source documents.

Each source is identified by its CELEX number, which names one specific version of a
legal act. Consolidated versions carry their date, so the text cannot change under us.
"""

from dataclasses import dataclass

PUBLICATIONS_OFFICE_URL = "http://publications.europa.eu/resource/celex/{celex}"


@dataclass(frozen=True)
class Source:
    key: str
    celex: str
    language: str  # ISO 639-2, as the Publications Office expects
    title: str
    expected_articles: int
    expected_annexes: int

    @property
    def url(self) -> str:
        return PUBLICATIONS_OFFICE_URL.format(celex=self.celex)

    @property
    def filename(self) -> str:
        return f"{self.celex}_{self.language}.xhtml.gz"


AI_ACT_EN = Source(
    key="ai_act_en",
    celex="02024R1689-20260727",
    language="eng",
    title=(
        "Regulation (EU) 2024/1689 (Artificial Intelligence Act), consolidated text of "
        "27 July 2026, incorporating Regulation (EU) 2026/1744"
    ),
    expected_articles=119,
    expected_annexes=14,
)

SOURCES = {s.key: s for s in [AI_ACT_EN]}
