"""Cuts sections into pieces small enough for the embedding model."""

import json
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from ecodesign.acts import Act, Lang
from ecodesign.parse import Section

# About 400 tokens of Polish text; the embedding model reads at most 512, headings included.
MAX_CHARS = 1200
CORPUS = Path(__file__).with_name("corpus.jsonl")


@dataclass(frozen=True)
class Chunk:
    id: str
    act: str
    celex: str
    lang: Lang
    unit: str
    headings: tuple[str, ...]
    text: str

    @property
    def title(self) -> str:
        return " > ".join((self.unit, *self.headings))


def _split_long(line: str) -> list[str]:
    """Splits a very long paragraph after sentences or semicolons."""
    if len(line) <= MAX_CHARS:
        return [line]
    parts: list[str] = [""]
    for sentence in re.split(r"(?<=[.;]) ", line):
        if parts[-1] and len(parts[-1]) + len(sentence) >= MAX_CHARS:
            parts.append("")
        parts[-1] = f"{parts[-1]} {sentence}".strip()
    return parts


def split_lines(lines: Iterable[str]) -> list[str]:
    """Groups lines into texts of up to MAX_CHARS. A table that is cut keeps its header row."""
    texts: list[str] = []
    current: list[str] = []
    header = ""
    for line in (part for whole in lines for part in _split_long(whole)):
        in_table = " | " in line or line.startswith("| ")
        if not in_table:
            header = ""
        if current and sum(map(len, current)) + len(line) > MAX_CHARS:
            texts.append("\n".join(current))
            current = [header] if header else []
        if in_table and not header:
            header = line
        current.append(line)
    if current:
        texts.append("\n".join(current))
    return texts


def chunk_act(act: Act, lang: Lang, sections: Iterable[Section]) -> list[Chunk]:
    pieces = [(section, text) for section in sections for text in split_lines(section.lines)]
    prefix = f"{act.number.replace('/', '-')}.{lang}"
    return [
        Chunk(f"{prefix}.{i}", act.number, act.celex, lang, s.unit, s.headings, text)
        for i, (s, text) in enumerate(pieces, start=1)
    ]


def save(chunks: Iterable[Chunk], path: Path = CORPUS) -> None:
    lines = (json.dumps(asdict(chunk), ensure_ascii=False) + "\n" for chunk in chunks)
    path.write_text("".join(lines), encoding="utf-8", newline="\n")


def load(path: Path = CORPUS) -> list[Chunk]:
    rows = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines())
    return [Chunk(**{**row, "headings": tuple(row["headings"])}) for row in rows]
