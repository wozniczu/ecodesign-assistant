"""Measures search (is the right passage found?) and answers (are they correct?)."""

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from ecodesign.acts import Lang
from ecodesign.agent import Answer
from ecodesign.chunks import Chunk
from ecodesign.search import Mode, Searcher

QUESTIONS = Path("evals/questions.json")


@dataclass(frozen=True)
class Passage:
    act: str
    unit: str
    text: str  # a fragment of the passage, so that expected results do not depend on chunking
    heading: str = ""  # the same sentence can appear in the parts about phones and tablets

    def matches(self, chunk: Chunk) -> bool:
        return (chunk.act, chunk.unit.lower()) == (self.act, self.unit.lower()) and (
            self.text in chunk.text and self.heading in chunk.title
        )


@dataclass(frozen=True)
class Question:
    id: str
    split: str  # "dev" is used to improve search, "test" only to report the result
    lang: Lang
    question: str
    expected: tuple[Passage, ...]  # any of them answers the question; empty: not in the acts
    answer: tuple[str, ...]  # facts that a correct answer contains; "|" separates spellings


def load_questions(path: Path = QUESTIONS) -> list[Question]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [
        Question(
            id=row["id"],
            split=row["split"],
            lang=row["lang"],
            question=row["question"],
            expected=tuple(Passage(*passage) for passage in row["expected"]),
            answer=tuple(row["answer"]),
        )
        for row in rows
    ]


def first_hit(question: Question, chunks: Iterable[Chunk]) -> int | None:
    """The position (from 1) of the first chunk that answers the question."""
    for rank, chunk in enumerate(chunks, start=1):
        if any(passage.matches(chunk) for passage in question.expected):
            return rank
    return None


@dataclass(frozen=True)
class SearchResult:
    ranks: dict[str, int | None]

    def recall(self, k: int) -> float:
        return sum(r is not None and r <= k for r in self.ranks.values()) / len(self.ranks)

    @property
    def mrr(self) -> float:
        return sum(1 / r for r in self.ranks.values() if r) / len(self.ranks)


def evaluate_search(
    searcher: Searcher, questions: Sequence[Question], mode: Mode, limit: int = 10
) -> SearchResult:
    return SearchResult(
        {
            q.id: first_hit(q, searcher.search(q.question, q.lang, limit=limit, mode=mode))
            for q in questions
            if q.expected
        }
    )


def is_correct(question: Question, answer: Answer) -> bool:
    """Out of scope: the agent has to refuse. Otherwise: answer with every expected fact."""
    if not question.expected:
        return not answer.answered
    return answer.answered and all(
        re.search(
            rf"(?<![\w,.])(?:{fact})(?:[,.]0{{1,2}})?(?!\w|[,.]\d)", answer.text, re.IGNORECASE
        )
        for fact in question.answer
    )
