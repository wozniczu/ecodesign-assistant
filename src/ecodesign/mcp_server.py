"""MCP server: lets an assistant such as Claude search the regulations by itself.

It needs no language model key, because the assistant that connects writes the answer.
"""

from mcp.server import MCPServer

from ecodesign.acts import ACTS, Lang, act_url
from ecodesign.chunks import Chunk
from ecodesign.config import Settings
from ecodesign.search import Searcher, open_searcher

_INSTRUCTIONS = """Current EU ecodesign and energy labelling rules for displays, smartphones,
tablets and standby power. Search with the words of legal texts, check in the place of a passage
which product it is about, and give the regulation and the place when you quote it."""


def _show(chunk: Chunk) -> str:
    source = act_url(chunk.celex, chunk.lang)
    return f"[{chunk.id}] Regulation (EU) {chunk.act}, {chunk.title}\n{source}\n{chunk.text}"


def create_server(searcher: Searcher) -> MCPServer:
    server = MCPServer("ecodesign", instructions=_INSTRUCTIONS)

    @server.tool()
    def list_regulations(lang: Lang = "pl") -> str:
        """The regulations that can be searched, with their topics."""
        return "\n".join(
            f"{act.number}: {act.topic[lang]} ({act_url(act.celex, lang)})" for act in ACTS
        )

    @server.tool()
    def search_regulations(query: str, lang: Lang = "pl", act: str | None = None) -> str:
        """Finds passages by meaning and keywords. Set act, e.g. "2023/826", to search only one."""
        found = searcher.search(query, lang, act)
        return "\n\n".join(map(_show, found)) or "Nothing found. Check the act number."

    @server.tool()
    def read_around(passage_id: str) -> str:
        """A passage with the two before and after it, in the order of the act."""
        return "\n\n".join(map(_show, searcher.around(passage_id))) or "Unknown passage id."

    return server


def main() -> None:
    with open_searcher(Settings()) as searcher:
        create_server(searcher).run("stdio")
