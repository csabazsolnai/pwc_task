"""Parse the consolidated AI Act XHTML into its legal structure.

Output is a flat list of `Provision`s: one per numbered article paragraph and one per
top-level annex point, each with its place in the act and whether Regulation (EU)
2026/1744 changed it. Chunking for retrieval is a separate step built on these.

EUR-Lex consolidated XHTML conventions used here:
- articles are `div#art_<n>` with a `p.title-article-norm` ("Article 6") and a
  `p.stitle-article-norm` (its title); numbered paragraphs are direct `div.norm`
  children whose first `span.no-parag` holds the number ("1.", "1a.");
- annexes are `div#anx_<roman>` with `p.title-annex-1` / `p.title-annex-2`; top-level
  points are direct `div.grid-list` children whose first `span` holds the number;
- chapters are `div#cpt_<roman>`;
- amendment markers are links titled "32026R1744: INSERTED|REPLACED|DELETED" (shown as
  ▼M1 or ►M1) and apply to what follows until the next ▼B marker.
"""

import copy
import re
from dataclasses import dataclass
from typing import Literal

from lxml import html
from lxml.html import HtmlElement

AMENDMENT_CELEX = "32026R1744"
MAX_REPEATED_INTRO_WORDS = 40
_MARKERS = re.compile(r"[▼►◄]\s*(?:M1|B|C\d*)?")


@dataclass
class Provision:
    kind: Literal["article", "annex"]
    number: str  # "6", "4a", "III"
    title: str  # "Classification rules for high-risk AI systems"
    part: str | None  # paragraph "1a", or "point 4" / "Section A" in annexes; None if whole
    chapter: str | None  # "Chapter III - High-risk AI systems"
    text: str
    amended: bool  # text inserted or replaced by Regulation (EU) 2026/1744

    @property
    def ref(self) -> str:
        """Human-readable reference: 'Article 6(1a)', 'Annex III, point 4'."""
        if self.kind == "article":
            return f"Article {self.number}" + (f"({self.part})" if self.part else "")
        return f"Annex {self.number}" + (f", {self.part}" if self.part else "")


def _text(el: HtmlElement) -> str:
    """All text of an element on one line, amendment markers removed."""
    return " ".join(_MARKERS.sub(" ", " ".join(el.itertext())).split())


def _clean(text: str | None) -> str:
    return " ".join(_MARKERS.sub(" ", text or "").split())


def _classes(el: HtmlElement) -> set[str]:
    return set((el.get("class") or "").split())


def _blocks(node: HtmlElement, depth: int = 0) -> list[tuple[int, str]]:
    """Text of `node` as (indent depth, line) blocks, keeping list items on their own lines.

    EUR-Lex renders a list item "(a) text" as a grid: column 1 holds the label, column 2
    the content (which may contain nested lists).
    """
    out: list[tuple[int, str]] = []
    if _clean(node.text):
        out.append((depth, _clean(node.text)))
    for child in node:
        cls = _classes(child)
        label_col = child.xpath("./div[contains(@class,'grid-list-column-1')]")
        body_col = child.xpath("./div[contains(@class,'grid-list-column-2')]")
        if "modref" in cls or child.tag in ("hr", "br"):
            pass
        elif label_col and body_col:
            label = _text(label_col[0])
            body = _blocks(body_col[0], depth + 1)
            if body:
                out.append((depth, f"{label} {body[0][1]}"))
                out += body[1:]
            else:
                out.append((depth, label))
        elif child.tag == "table":
            for row in child.xpath(".//tr"):
                cells = [_text(c) for c in row.xpath("./td|./th")]
                if any(cells):
                    out.append((depth, " | ".join(cells)))
        elif child.tag in ("p", "span", "a") or not len(child):
            if _text(child):
                out.append((depth, _text(child)))
        else:
            out += _blocks(child, depth)
        if _clean(child.tail):
            out.append((depth, _clean(child.tail)))
    return out


def _render_one(el: HtmlElement) -> str:
    """Render a single element, including when it is itself a list item."""
    wrapper = html.Element("div")
    clone = copy.deepcopy(el)
    clone.tail = None
    wrapper.append(clone)
    return _render(wrapper)


def _render(node: HtmlElement) -> str:
    """Multi-line text: one line per paragraph or list item, nested items indented."""
    blocks = _blocks(node)
    lines: list[str] = []
    for depth, text in blocks:
        # A paragraph number ("1.") is its own block; join it with the text that follows.
        if lines and re.fullmatch(r"\d+[a-z]*\.", lines[-1].strip()):
            lines[-1] = f"{lines[-1]} {text}"
        else:
            lines.append("  " * depth + text)
    return "\n".join(lines)


class _MarkerIndex:
    """Which amendment marker is in force at each point of the document."""

    def __init__(self, root: HtmlElement) -> None:
        self.order: dict[HtmlElement, int] = {}
        self.markers: list[tuple[int, bool]] = []  # (position, is_amendment)
        for i, el in enumerate(root.iter()):
            self.order[el] = i
            if el.tag == "a":
                title = el.get("title", "")
                label = (el.text or "").strip()
                if title.startswith(AMENDMENT_CELEX):
                    self.markers.append((i, True))
                elif label in ("▼B", "►B"):
                    self.markers.append((i, False))

    def is_amended(self, el: HtmlElement) -> bool:
        start = self.order[el]
        end = start + sum(1 for _ in el.iter()) - 1
        in_force = False
        for pos, amended in self.markers:
            if pos < start:
                in_force = amended
            elif pos <= end and amended:
                return True
            elif pos > end:
                break
        return in_force


def _chapter_title(article: HtmlElement) -> str | None:
    """'CHAPTER III - HIGH-RISK AI SYSTEMS › SECTION 3 - Obligations of providers ...'."""
    parts = []
    for anc in article.iterancestors():
        anc_id = anc.get("id") or ""
        if anc_id.startswith("cpt_"):  # chapter (cpt_III) or section (cpt_III.sct_3)
            titles = anc.xpath("./p[contains(@class,'title-division-1')]")
            subtitles = anc.xpath("./p[contains(@class,'title-division-2')]")
            title = " - ".join(_text(t) for t in titles[:1] + subtitles[:1] if _text(t))
            parts.append(title or anc_id)
    return " › ".join(reversed(parts)) or None


def _join(elements: list[HtmlElement]) -> str:
    text = "\n".join(_render_one(e) for e in elements)
    return "\n".join(line for line in text.splitlines() if line.strip())


def _group(
    children: list[HtmlElement], starts_group
) -> tuple[list[HtmlElement], list[list[HtmlElement]]]:
    """Split children into an introduction and groups, each starting where `starts_group`.

    A numbered paragraph or point often continues in unnumbered siblings (further
    subparagraphs), which belong to the group before them.
    """
    intro: list[HtmlElement] = []
    groups: list[list[HtmlElement]] = []
    for child in children:
        if "modref" in _classes(child) or child.tag in ("hr", "br"):
            continue
        if starts_group(child):
            groups.append([child])
        elif groups:
            groups[-1].append(child)
        else:
            intro.append(child)
    return intro, groups


def _is_numbered_paragraph(el: HtmlElement) -> bool:
    return el.tag == "div" and bool(el.xpath("./span[contains(@class,'no-parag')]"))


def _is_list_point(el: HtmlElement) -> bool:
    return el.tag == "div" and bool(el.xpath("./div[contains(@class,'grid-list-column-1')]"))


def _parse_article(el: HtmlElement, markers: _MarkerIndex) -> list[Provision]:
    number = el.get("id").removeprefix("art_")
    title_el = el.xpath(".//p[contains(@class,'stitle-article-norm')]")
    title = _text(title_el[0]) if title_el else ""
    chapter = _chapter_title(el)
    body = [
        c for c in el if "title-article-norm" not in _classes(c) and "eli-title" not in _classes(c)
    ]
    intro, groups = _group(body, _is_numbered_paragraph)
    if not groups:
        return [
            Provision("article", number, title, None, chapter, _join(intro), markers.is_amended(el))
        ]
    out = []
    for i, group in enumerate(groups):
        elements = intro + group if i == 0 else group
        label = _text(group[0].xpath("./span[contains(@class,'no-parag')]")[0]).rstrip(".")
        amended = any(markers.is_amended(e) for e in group)
        out.append(Provision("article", number, title, label, chapter, _join(elements), amended))
    return out


def _is_section_heading(el: HtmlElement) -> bool:
    return "title-gr-seq-level-1" in _classes(el)


def _section_label(heading: str) -> str:
    """'Section A — Information ...' -> 'Section A'; '3. Quality management system' -> 'point 3'."""
    if m := re.match(r"(Section [A-Z]+)\b", heading):
        return m.group(1)
    if m := re.match(r"(\d+)\.", heading):
        return f"point {m.group(1)}"
    return heading[:60]


def _parse_annex(el: HtmlElement, markers: _MarkerIndex) -> list[Provision]:
    """Annexes come in several layouts; split by section headings if present, otherwise by
    numbered points, otherwise keep the annex whole (e.g. Annex II's unnumbered bullets)."""
    number = el.get("id").removeprefix("anx_")
    titles = (
        el.xpath("./p[contains(@class,'title-annex-2')]")
        or el.xpath("./p[contains(@class,'title-annex-1')]")[1:2]
    )
    title = _text(titles[0]) if titles else ""
    body = [c for c in el if not any(k.startswith("title-annex") for k in _classes(c))]

    def whole() -> list[Provision]:
        return [Provision("annex", number, title, None, None, _join(body), markers.is_amended(el))]

    if any(_is_section_heading(c) for c in body):
        intro, groups = _group(body, _is_section_heading)
        # A heading directly followed by another ("Section 1", then its title) starts one section.
        merged: list[list[HtmlElement]] = []
        for group in groups:
            if merged and len(merged[-1]) == 1:
                merged[-1] += group
            else:
                merged.append(group)
        groups = merged
        labels = [_section_label(_text(g[0])) for g in groups]
    else:
        intro, groups = _group(body, _is_list_point)
        labels = [
            "point "
            + _text(g[0].xpath("./div[contains(@class,'grid-list-column-1')]")[0]).rstrip(".")
            for g in groups
        ]
        if not groups or any(label == "point —" for label in labels):
            return whole()
    if len(set(labels)) != len(labels):
        return whole()

    out = []
    intro_text = _join(intro)
    if len(intro_text.split()) > MAX_REPEATED_INTRO_WORDS:
        out.append(
            Provision("annex", number, title, None, None, intro_text, markers.is_amended(el))
        )
        intro_text = ""
    for label, group in zip(labels, groups, strict=True):
        # A short introduction ("High-risk AI systems pursuant to Article 6(2) are ...") is
        # repeated in each part so that the part makes sense on its own.
        text = "\n".join(t for t in (intro_text, _join(group)) if t)
        amended = any(markers.is_amended(e) for e in group)
        out.append(Provision("annex", number, title, label, None, text, amended))
    return out


def parse(raw: bytes) -> list[Provision]:
    root = html.fromstring(raw)
    markers = _MarkerIndex(root)
    provisions: list[Provision] = []
    for el in root.xpath("//div[starts-with(@id,'art_') or starts-with(@id,'anx_')]"):
        el_id = el.get("id")
        if "." in el_id:  # sub-elements such as art_6.tit_1
            continue
        if el_id.startswith("art_"):
            provisions += _parse_article(el, markers)
        else:
            provisions += _parse_annex(el, markers)
    return provisions
