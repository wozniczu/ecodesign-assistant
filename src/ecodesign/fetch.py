"""Downloads the regulations from the EU Publications Office."""

import httpx

from ecodesign.acts import ACTS, LANGS, Act, Lang
from ecodesign.chunks import Chunk, chunk_act
from ecodesign.parse import parse_act

_URL = "https://publications.europa.eu/resource/celex/"
_LANGUAGE = {"pl": "pol", "en": "eng"}


def download(client: httpx.Client, act: Act, lang: Lang) -> bytes:
    headers = {
        "Accept": "application/xhtml+xml, text/html",
        "Accept-Language": _LANGUAGE[lang],
    }
    response = client.get(_URL + act.celex, headers=headers)
    response.raise_for_status()
    return response.content


def fetch_corpus() -> list[Chunk]:
    chunks: list[Chunk] = []
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for act in ACTS:
            counts = set()
            for lang in LANGS:
                sections = parse_act(download(client, act, lang), lang)
                counts.add(len(sections))
                chunks += chunk_act(act, lang, sections)
            # Both languages have the same structure, so a difference means a parsing error.
            if len(counts) != 1 or 0 in counts:
                raise ValueError(f"{act.celex}: section counts differ between languages: {counts}")
    return chunks
