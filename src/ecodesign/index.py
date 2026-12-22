"""Builds the search tables. The whole index is replaced in one transaction."""

from collections import Counter
from collections.abc import Sequence
from typing import Any

import psycopg
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

from ecodesign.acts import ACTS
from ecodesign.chunks import Chunk
from ecodesign.embed import Embedder
from ecodesign.terms import terms

Connection = psycopg.Connection[tuple[Any, ...]]
Pool = ConnectionPool[Connection]

# With about a thousand chunks an exact scan takes milliseconds, so there is no vector index.
_SCHEMA = """
DROP TABLE IF EXISTS term, chunk, index_info;
CREATE TABLE chunk (
    id text PRIMARY KEY,
    position integer NOT NULL,
    act text NOT NULL,
    celex text NOT NULL,
    lang text NOT NULL,
    unit text NOT NULL,
    headings text[] NOT NULL,
    text text NOT NULL,
    length integer NOT NULL,
    embedding vector NOT NULL
);
CREATE TABLE term (
    term text NOT NULL,
    chunk_id text NOT NULL REFERENCES chunk,
    count integer NOT NULL,
    PRIMARY KEY (term, chunk_id)
);
CREATE TABLE index_info (embedding_model text NOT NULL);
"""


def _configure(connection: Connection) -> None:
    connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(connection)


def open_pool(url: str) -> Pool:
    """Connections in autocommit mode; each search is a few separate SELECTs."""
    return ConnectionPool(
        url, min_size=1, max_size=5, kwargs={"autocommit": True}, configure=_configure, open=True
    )


def searchable_text(chunk: Chunk) -> str:
    """The body alone may not say which product it is about, so the topic and headings are added."""
    topic = next(act.topic[chunk.lang] for act in ACTS if act.number == chunk.act)
    return f"{topic}\n{chunk.title}\n{chunk.text}"


def build_index(connection: Connection, chunks: Sequence[Chunk], embedder: Embedder) -> None:
    texts = [searchable_text(chunk) for chunk in chunks]
    words = [Counter(terms(text)) for text in texts]
    vectors = embedder.passages(texts)
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute(_SCHEMA)
        cursor.executemany(
            "INSERT INTO chunk VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (c.id, i, c.act, c.celex, c.lang, c.unit, list(c.headings), c.text, n.total(), v)
                for i, (c, n, v) in enumerate(zip(chunks, words, vectors, strict=True))
            ],
        )
        with cursor.copy("COPY term FROM STDIN") as copy:
            for chunk, counts in zip(chunks, words, strict=True):
                for term, count in counts.items():
                    copy.write_row((term, chunk.id, count))
        cursor.execute("INSERT INTO index_info VALUES (%s)", (embedder.name,))
