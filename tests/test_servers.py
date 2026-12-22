import asyncio

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from test_agent import SEARCH, Script, submit

from ecodesign.api import app
from ecodesign.mcp_server import create_server
from ecodesign.search import Searcher


@pytest.fixture
def client(searcher: Searcher) -> TestClient:
    app.state.searcher = searcher
    app.state.model = None
    return TestClient(app)


def test_search_works_without_a_language_model(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"ok": True, "answers": False}
    found = client.get("/api/search", params={"q": "logo kadmu", "limit": 3}).json()
    assert len(found) == 3
    assert found[0]["url"].startswith("https://eur-lex.europa.eu/")
    assert client.post("/api/ask", json={"question": "Ile watów?"}).status_code == 503


def test_ask_returns_the_answer_with_citations(client: TestClient) -> None:
    app.state.model = Script([SEARCH], [submit("Limity maksymalne | 0,30 | 0,50")])
    body = client.post("/api/ask", json={"question": "Ile watów w czuwaniu?"}).json()
    assert body["answered"]
    assert body["citations"][0]["quote"] == "Limity maksymalne | 0,30 | 0,50"


def test_too_long_questions_are_rejected(client: TestClient) -> None:
    assert client.post("/api/ask", json={"question": "a" * 501}).status_code == 422


def test_mcp_tools(searcher: Searcher) -> None:
    async def call(name: str, **arguments: str) -> str:
        async with Client(create_server(searcher)) as mcp:
            assert len((await mcp.list_tools()).tools) == 3
            result = await mcp.call_tool(name, arguments)
            assert not result.is_error
            return str(result.content[0].text)  # type: ignore[union-attr]

    assert "2023/826" in asyncio.run(call("list_regulations", lang="en"))
    found = asyncio.run(call("search_regulations", query="logo kadmu", act="2019/2021"))
    assert "Gill Sans" in found
    assert "[2023-826.pl.12]" in asyncio.run(call("read_around", passage_id="2023-826.pl.10"))
