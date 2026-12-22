"""Puts search results in a better order by reading each one together with the question."""

from collections.abc import Sequence
from typing import Protocol

from fastembed.rerank.cross_encoder import TextCrossEncoder


class Reranker(Protocol):
    def scores(self, query: str, texts: Sequence[str]) -> list[float]: ...


class CrossEncoder:
    """More accurate than comparing embeddings, but too slow to run on the whole corpus."""

    def __init__(self, name: str, cache: str | None = None) -> None:
        self._model = TextCrossEncoder(name, cache_dir=cache)

    def scores(self, query: str, texts: Sequence[str]) -> list[float]:
        # Small batches: a batch is padded to its longest text.
        return [float(score) for score in self._model.rerank(query, texts, batch_size=4)]
