"""Splits the HTML of a regulation into sections that follow its own structure."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from lxml import html

# EUR-Lex uses different class names in consolidated texts and in acts as published ("oj-").
_ARTICLE = {"title-article-norm", "oj-ti-art"}
_ANNEX = {"title-annex-1", "oj-doc-ti"}
_SUBTITLE = {"stitle-article-norm", "title-annex-2", "oj-sti-art"}
_GROUP = re.compile(r"^(?:title-gr-seq-level-|oj-ti-grseq-)(\d)$")
# Amendment markers, footnotes and signatures are not part of the rules.
_SKIP = {"modref", "arrow", "footnote", "oj-note", "oj-signatory", "oj-final", "separator"}
_SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_FORMULA = {"pl": "[wzór lub rysunek: zobacz tekst aktu]", "en": "[formula or figure: see the act]"}


@dataclass(frozen=True)
class Section:
    unit: str  # "Artykuł 3" or "ZAŁĄCZNIK II"
    headings: tuple[str, ...]  # titles below the unit, from general to specific
    lines: tuple[str, ...]


def _clean(text: str) -> str:
    without_marks = re.sub(r"[►▼◄](?:[MCB]\d*)?", " ", text)  # marks of amended passages
    return re.sub(r"\s+", " ", without_marks).strip()


def _classes(node: html.HtmlElement) -> set[str]:
    return set((node.get("class") or "").split())


def _inline(node: html.HtmlElement, lang: str) -> str:
    parts = [node.text or ""]
    for child in node:
        if isinstance(child.tag, str) and not _classes(child) & _SKIP:
            text = _formula(lang) if child.tag == "img" else _inline(child, lang)
            if "superscript" in _classes(child) or child.tag == "sup":
                text = text.translate(_SUPERSCRIPT)
            parts.append(text)
        parts.append(child.tail or "")
    return "".join(parts)


def _formula(lang: str) -> str:
    return f" {_FORMULA[lang]} "


_BLOCKS = {"p", "div", "table", "tbody", "tr", "td", "ul", "ol", "li", "section"}


def _is_leaf(node: html.HtmlElement) -> bool:
    return not any(isinstance(d.tag, str) and d.tag in _BLOCKS for d in node.iterdescendants())


def _with_label(label: str, lines: list[str]) -> list[str]:
    return [f"{label} {lines[0]}", *lines[1:]] if lines else [label]


def _lines(node: html.HtmlElement, lang: str) -> list[str]:
    """The text of a node, one line for each paragraph, list item or table row."""
    if not isinstance(node.tag, str) or _classes(node) & _SKIP:
        return []
    if node.tag == "table":
        return _table_lines(node, lang)
    if node.tag == "img":
        return [_formula(lang).strip()]
    if _is_leaf(node):
        text = _clean(_inline(node, lang))
        return [text] if text else []
    label = ""
    result: list[str] = []
    if node.text and node.text.strip():
        result.append(_clean(node.text))
    for child in node:
        if isinstance(child.tag, str):
            if _classes(child) & {"no-parag", "grid-list-column-1"}:
                label = _clean(_inline(child, lang))
            else:
                lines = _lines(child, lang)
                result += _with_label(label, lines) if label and lines else lines
                label = "" if lines else label
        if child.tail and child.tail.strip():
            result.append(_clean(child.tail))
    return result


def _table_lines(table: html.HtmlElement, lang: str) -> list[str]:
    rows = [r for r in table.iterdescendants("tr") if next(r.iterancestors("table")) is table]
    cells = [[c for c in row if c.tag in ("td", "th")] for row in rows]
    # Published acts lay out lists as tables: a narrow cell with "a)" and a cell with the text.
    if all(len(row) == 2 and len(_clean(_inline(row[0], lang))) <= 6 for row in cells):
        result = []
        for label, text in cells:
            result += _with_label(_clean(_inline(label, lang)), _lines(text, lang))
        return result
    joined = (" | ".join(" ".join(_lines(cell, lang)) for cell in row) for row in cells)
    return [line for line in joined if line.strip(" |")]


def _walk(node: html.HtmlElement, lang: str) -> Iterator[tuple[str, int, str]]:
    """Yields ("unit" | "subtitle" | "group" | "line", level, text) in document order."""
    for child in node:
        if not isinstance(child.tag, str):
            continue
        classes = _classes(child)
        group = next((m for c in classes if (m := _GROUP.match(c))), None)
        if classes & (_ARTICLE | _ANNEX):
            yield "unit", 0, _clean(_inline(child, lang))
        elif classes & _SUBTITLE:
            yield "subtitle", 0, _clean(_inline(child, lang))
        elif group:
            yield "group", int(group[1]), _clean(_inline(child, lang))
        elif child.tag != "table" and _has_headings(child):
            yield from _walk(child, lang)
        else:
            for line in _lines(child, lang):
                yield "line", 0, line


def _has_headings(node: html.HtmlElement) -> bool:
    for d in node.iterdescendants():
        if isinstance(d.tag, str):
            classes = _classes(d)
            if classes & (_ARTICLE | _ANNEX | _SUBTITLE) or any(_GROUP.match(c) for c in classes):
                return True
    return False


def parse_act(source: bytes, lang: str) -> list[Section]:
    """Sections in document order. Everything before the first article is left out."""
    root = html.fromstring(source, parser=html.HTMLParser(encoding="utf-8"))
    sections: list[Section] = []
    unit = ""
    headings: dict[int, str] = {}
    lines: list[str] = []

    def flush() -> None:
        if unit and lines:
            path = tuple(headings[level] for level in sorted(headings))
            sections.append(Section(unit, path, tuple(lines)))
        lines.clear()

    for kind, level, text in _walk(root, lang):
        if kind == "unit":
            # "oj-doc-ti" also marks the title of the act, before the first article.
            if not unit and not re.match(r"(artykuł|article)\b", text, re.IGNORECASE):
                continue
            # The second line of an annex title has the same class in published acts.
            if unit and not re.match(r"(artykuł|article|załącznik|annex)\b", text, re.IGNORECASE):
                headings[0] = text
                continue
            flush()
            unit, headings = text, {}
        elif kind == "line":
            lines.append(text)
        elif text:
            flush()
            headings = {k: v for k, v in headings.items() if k < level} if kind == "group" else {}
            headings[level] = text
    flush()
    return sections
