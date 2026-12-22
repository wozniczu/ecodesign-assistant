from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from openai import OpenAIError
from pydantic import BaseModel, Field

from ecodesign.acts import ACTS, Lang, act_url
from ecodesign.agent import Agent, Answer
from ecodesign.chunks import Chunk
from ecodesign.config import Settings
from ecodesign.llm import MissingModelError, OpenAIChat
from ecodesign.search import open_searcher


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    lang: Lang = "pl"


class PassageOut(BaseModel):
    id: str
    act: str
    place: str
    text: str
    url: str

    @classmethod
    def of(cls, chunk: Chunk) -> "PassageOut":
        return cls(
            id=chunk.id,
            act=chunk.act,
            place=chunk.title,
            text=chunk.text,
            url=act_url(chunk.celex, chunk.lang),
        )


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    with open_searcher(settings) as searcher:
        app.state.searcher = searcher
        try:
            app.state.model = OpenAIChat(settings)
        except MissingModelError:
            app.state.model = None  # search still works
        yield


app = FastAPI(title="Ecodesign assistant", lifespan=_lifespan)


@app.get("/api/health")
def health(request: Request) -> dict[str, bool]:
    request.app.state.searcher.get([])
    return {"ok": True, "answers": request.app.state.model is not None}


@app.get("/api/acts")
def acts(lang: Lang = "pl") -> list[dict[str, str]]:
    return [
        {"act": act.number, "topic": act.topic[lang], "url": act_url(act.celex, lang)}
        for act in ACTS
    ]


@app.get("/api/search")
def search(
    request: Request,
    q: Annotated[str, Query(min_length=2, max_length=300)],
    lang: Lang = "pl",
    act: str | None = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 6,
) -> list[PassageOut]:
    return [PassageOut.of(c) for c in request.app.state.searcher.search(q, lang, act, limit)]


@app.post("/api/ask")
def ask(request: Request, body: Ask) -> Answer:
    state = request.app.state
    if state.model is None:
        raise HTTPException(503, "No language model is configured")
    today = datetime.now(UTC).date().isoformat()
    try:
        return Agent(state.searcher, state.model, today).ask(body.question, body.lang)
    except OpenAIError as error:
        raise HTTPException(502, "The language model did not answer") from error
