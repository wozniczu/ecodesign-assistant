import os
import zlib
from collections.abc import Iterable, Iterator, Sequence

import numpy as np
import psycopg
import pytest

from ecodesign.chunks import Chunk, load
from ecodesign.embed import Vector
from ecodesign.index import build_index, open_pool
from ecodesign.search import Searcher
from ecodesign.terms import terms

DATABASE_URL = os.environ.get(
    "ECODESIGN_TEST_DATABASE_URL",
    "postgresql://ecodesign:ecodesign@localhost:5434/ecodesign_test",
)


class WordEmbedder:
    """Stands in for the real model: texts with the same words get similar vectors."""

    name = "words"
    dim = 256

    def passages(self, texts: Iterable[str]) -> list[Vector]:
        return [self.query(text) for text in texts]

    def query(self, text: str) -> Vector:
        vector = np.full(self.dim, 1e-3, dtype=np.float32)
        for term in terms(text):
            vector[zlib.crc32(term.encode()) % self.dim] += 1
        return vector


class WordReranker:
    """Stands in for the real model: counts the words shared with the query."""

    def scores(self, query: str, texts: Sequence[str]) -> list[float]:
        wanted = set(terms(query))
        return [float(len(wanted & set(terms(text)))) for text in texts]


@pytest.fixture(scope="session")
def corpus() -> list[Chunk]:
    return load()


@pytest.fixture(scope="session")
def searcher(corpus: list[Chunk]) -> Iterator[Searcher]:
    server, _, name = DATABASE_URL.rpartition("/")
    with psycopg.connect(f"{server}/postgres", autocommit=True) as admin:
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            admin.execute(
                psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(name))
            )
    with open_pool(DATABASE_URL) as pool:
        with pool.connection() as connection:
            build_index(connection, corpus, WordEmbedder())
        yield Searcher(pool, WordEmbedder(), WordReranker())
