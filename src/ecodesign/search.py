"""Search in two steps.

1. By meaning (embeddings) and by keywords (BM25), with both rankings merged.
2. The best candidates are sorted again by a more accurate, slower model.
"""

from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Literal

from ecodesign.acts import Lang
from ecodesign.chunks import Chunk
from ecodesign.config import Settings
from ecodesign.embed import E5Embedder, Embedder
from ecodesign.index import Pool, open_pool, searchable_text
from ecodesign.rerank import CrossEncoder, Reranker
from ecodesign.terms import terms

Mode = Literal["reranked", "hybrid", "vector", "keyword"]
MODES: tuple[Mode, ...] = ("reranked", "hybrid", "vector", "keyword")
_CANDIDATES = 30
_RRF_K = 60  # the usual constant of reciprocal rank fusion

_COLUMNS = "id, act, celex, lang, unit, headings, text"

_BM25 = """
WITH scope AS (
    SELECT id, length FROM chunk
    WHERE lang = %(lang)s AND (%(act)s::text IS NULL OR act = %(act)s)
), stats AS (
    SELECT count(*)::float AS n, avg(length)::float AS avg_length FROM scope
), found AS (
    SELECT t.term, t.count, s.id, s.length, count(*) OVER (PARTITION BY t.term) AS df
    FROM term t JOIN scope s ON s.id = t.chunk_id WHERE t.term = ANY(%(terms)s)
)
SELECT id FROM found, stats
GROUP BY id
ORDER BY sum(
    ln(1 + (n - df + 0.5) / (df + 0.5)) * count * 2.2
    / (count + 1.2 * (0.25 + 0.75 * length / avg_length))
) DESC, id
LIMIT %(limit)s
"""


@dataclass(frozen=True)
class Searcher:
    pool: Pool
    embedder: Embedder
    reranker: Reranker

    def search(
        self,
        query: str,
        lang: Lang,
        act: str | None = None,
        limit: int = 6,
        mode: Mode = "reranked",
    ) -> list[Chunk]:
        rankings = []
        if mode != "keyword":
            rankings.append(self._by_meaning(query, lang, act))
        if mode != "vector":
            rankings.append(self._by_keywords(query, lang, act))
        scores: defaultdict[str, float] = defaultdict(float)
        for ranking in rankings:
            for rank, chunk_id in enumerate(ranking, start=1):
                scores[chunk_id] += 1 / (_RRF_K + rank)
        best = sorted(scores, key=lambda i: (-scores[i], i))
        if mode != "reranked":
            return self.get(best[:limit])
        candidates = self.get(best[:_CANDIDATES])
        if not candidates:
            return []
        relevance = self.reranker.scores(query, [searchable_text(c) for c in candidates])
        order = sorted(range(len(candidates)), key=lambda i: -relevance[i])
        return [candidates[i] for i in order[:limit]]

    def get(self, ids: list[str]) -> list[Chunk]:
        """The chunks with the given ids, in the same order. Unknown ids are skipped."""
        rows = self._rows(f"SELECT {_COLUMNS} FROM chunk WHERE id = ANY(%s)", (ids,))
        found = {row[0]: _chunk(row) for row in rows}
        return [found[i] for i in ids if i in found]

    def around(self, chunk_id: str, distance: int = 2) -> list[Chunk]:
        """A chunk with its neighbours from the same act and language version."""
        rows = self._rows(
            f"SELECT {_COLUMNS} FROM chunk JOIN"
            " (SELECT celex AS c, lang AS l, position AS p FROM chunk WHERE id = %s) AS middle"
            " ON celex = c AND lang = l AND abs(position - p) <= %s ORDER BY position",
            (chunk_id, distance),
        )
        return [_chunk(row) for row in rows]

    def _by_meaning(self, query: str, lang: Lang, act: str | None) -> list[str]:
        rows = self._rows(
            "SELECT id FROM chunk WHERE lang = %s AND (%s::text IS NULL OR act = %s)"
            " ORDER BY embedding <=> %s, id LIMIT %s",
            (lang, act, act, self.embedder.query(query), _CANDIDATES),
        )
        return [row[0] for row in rows]

    def _by_keywords(self, query: str, lang: Lang, act: str | None) -> list[str]:
        params = {"lang": lang, "act": act, "terms": terms(query), "limit": _CANDIDATES}
        return [row[0] for row in self._rows(_BM25, params)]

    def _rows(self, sql: Any, params: Any) -> list[tuple[Any, ...]]:
        with self.pool.connection() as connection:
            return connection.execute(sql, params).fetchall()


@contextmanager
def open_searcher(settings: Settings) -> Iterator[Searcher]:
    with open_pool(settings.database_url) as pool:
        yield Searcher(
            pool,
            E5Embedder(settings.embedding_model, settings.model_cache),
            CrossEncoder(settings.reranker_model, settings.model_cache),
        )


def _chunk(row: tuple[Any, ...]) -> Chunk:
    chunk_id, act, celex, lang, unit, headings, text = row
    return Chunk(chunk_id, act, celex, lang, unit, tuple(headings), text)
