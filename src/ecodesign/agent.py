"""The agent: searches the acts, writes an answer and has its quotes checked.

model -> tools -> model -> ... -> check -> end
                    ^                |
                    +--- bad quote --+
"""

import json
import operator
import re
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, ValidationError

from ecodesign.acts import ACTS, Lang, act_url
from ecodesign.chunks import Chunk
from ecodesign.llm import ChatModel, Message, ToolCall
from ecodesign.search import Searcher

MAX_SEARCH_CALLS = 7
MAX_CORRECTIONS = 2
# Late answers can be corrected too, so submitting has its own calls.
MAX_MODEL_CALLS = MAX_SEARCH_CALLS + MAX_CORRECTIONS + 1
_MIN_QUOTE = 8

_PROMPT = """You answer questions about EU ecodesign and energy labelling regulations.
Use only the passages returned by the tools, never your own knowledge.

Regulations you can search:
{acts}

How to work:
- Search with the words used in legal texts, in {language}. Tablets are called "{tablet}" there.
- Set "act" when you know which regulation applies. Search again with other words if needed.
- Requirements differ between products (smartphones, other mobile phones, tablets, cordless
  phones), so check in the heading that the passage is about the product in the question.
- Limits can change with time. Today is {today}: give the one that applies now.
- Keep conditions such as "if" or "where": a duty that applies only to some must not sound general.
- When a passage is an exception or an alternative to another rule, find and give the main rule too.
- Finish with submit_answer. Write the answer in {language}, in one to four plain sentences,
  without passage ids.
- Each fact needs a citation: the passage id and a short quote copied exactly from the passage.
- If the passages do not answer the question, submit answered=false and say what is missing."""

_STOP_SEARCHING: Message = {
    "role": "user",
    "content": "You cannot search any more. Call submit_answer now.",
}

_NO_ANSWER: dict[Lang, str] = {
    "pl": "Nie udało się ustalić odpowiedzi, którą potwierdzałby tekst przepisów.",
    "en": "No answer confirmed by the text of the regulations was found.",
}


class SearchArgs(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    act: str | None = Field(None, description='Number of the regulation, for example "2023/826"')


class ReadArgs(BaseModel):
    id: str = Field(description="Passage id; returns it with the passages before and after it")


class Quote(BaseModel):
    id: str = Field(description="Passage id")
    quote: str = Field(description="Copied exactly, one sentence or table row at most")


class SubmitArgs(BaseModel):
    answered: bool
    answer: str = Field(min_length=1)
    citations: list[Quote] = Field(default_factory=list)


def _tool(name: str, description: str, args: type[BaseModel]) -> dict[str, Any]:
    function = {"name": name, "description": description, "parameters": args.model_json_schema()}
    return {"type": "function", "function": function}


_SUBMIT = _tool("submit_answer", "Give the final answer.", SubmitArgs)
_TOOLS = [
    _tool("search", "Search the regulations.", SearchArgs),
    _tool("read_around", "Read a passage together with its neighbours.", ReadArgs),
    _SUBMIT,
]


class Citation(BaseModel):
    act: str
    place: str
    quote: str
    url: str


class Answer(BaseModel):
    answered: bool
    text: str
    citations: list[Citation] = []
    searches: list[str] = []
    input_tokens: int = 0
    output_tokens: int = 0


class State(TypedDict):
    lang: Lang
    messages: Annotated[list[Message], operator.add]
    passages: Annotated[dict[str, Chunk], operator.or_]  # everything the model has seen
    searches: Annotated[list[str], operator.add]
    calls: tuple[ToolCall, ...]
    model_calls: Annotated[int, operator.add]
    corrections: Annotated[int, operator.add]
    input_tokens: Annotated[int, operator.add]
    output_tokens: Annotated[int, operator.add]
    result: Answer | None


def _comparable(text: str) -> str:
    text = re.sub(r"[„”“\"'’‘]", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def wrong_quotes(submitted: SubmitArgs, passages: dict[str, Chunk]) -> list[str]:
    """Reasons to reject the citations; empty when each quote is really in its passage."""
    if submitted.answered and not submitted.citations:
        return ["an answer needs at least one citation"]
    problems = []
    for citation in submitted.citations:
        passage = passages.get(citation.id)
        quote = _comparable(citation.quote)
        if passage is None:
            problems.append(f"passage {citation.id} was not returned by any tool")
        elif len(quote) < _MIN_QUOTE:
            problems.append(f'the quote "{citation.quote}" is too short')
        elif quote not in _comparable(passage.text):
            problems.append(f'"{citation.quote}" is not an exact quote from {citation.id}')
    return problems


def _show(chunk: Chunk) -> str:
    return f"[{chunk.id}] Regulation (EU) {chunk.act}, {chunk.title}\n{chunk.text}"


def _tool_message(call: ToolCall, content: str) -> Message:
    return {"role": "tool", "tool_call_id": call.id, "content": content}


class Agent:
    def __init__(self, searcher: Searcher, model: ChatModel, today: str) -> None:
        self._searcher = searcher
        self._model = model
        self._today = today
        graph = StateGraph(State)
        graph.add_node("model", self._ask_model)
        graph.add_node("tools", self._run_tools)
        graph.add_node("check", self._check)
        graph.add_edge(START, "model")
        graph.add_conditional_edges("model", self._after_model, ["model", "tools", "check", END])
        graph.add_edge("tools", "model")
        graph.add_conditional_edges("check", self._after_check, ["model", END])
        self._graph = graph.compile()

    def ask(self, question: str, lang: Lang = "pl") -> Answer:
        prompt = _PROMPT.format(
            acts="\n".join(f"- {act.number}: {act.topic[lang]}" for act in ACTS),
            language={"pl": "Polish", "en": "English"}[lang],
            tablet={"pl": "komputery typu slate", "en": "slate tablets"}[lang],
            today=self._today,
        )
        state = self._graph.invoke(
            {
                "lang": lang,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": question},
                ],
                "passages": {},
                "searches": [],
                "calls": (),
                "model_calls": 0,
                "corrections": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "result": None,
            },
            {"recursion_limit": 4 * MAX_MODEL_CALLS},
        )
        result: Answer = state["result"] or Answer(answered=False, text=_NO_ANSWER[lang])
        return result.model_copy(
            update={key: state[key] for key in ("searches", "input_tokens", "output_tokens")}
        )

    def _ask_model(self, state: State) -> dict[str, Any]:
        messages = [_STOP_SEARCHING] if state["model_calls"] == MAX_SEARCH_CALLS else []
        tools = _TOOLS if state["model_calls"] < MAX_SEARCH_CALLS else [_SUBMIT]
        reply = self._model.complete(state["messages"] + messages, tools)
        messages.append(reply.message)
        if not reply.calls:
            messages.append({"role": "user", "content": "Finish by calling submit_answer."})
        return {
            "messages": messages,
            "calls": reply.calls,
            "model_calls": 1,
            "input_tokens": reply.input_tokens,
            "output_tokens": reply.output_tokens,
        }

    def _after_model(self, state: State) -> str:
        if any(call.name == "submit_answer" for call in state["calls"]):
            return "check"
        if state["model_calls"] >= MAX_MODEL_CALLS:
            return END
        return "tools" if state["calls"] else "model"

    def _run_tools(self, state: State) -> dict[str, Any]:
        messages: list[Message] = []
        passages: dict[str, Chunk] = {}
        searches: list[str] = []
        for call in state["calls"]:
            try:
                if call.name == "search":
                    args = SearchArgs.model_validate_json(call.arguments)
                    searches.append(args.query)
                    found = self._searcher.search(args.query, state["lang"], args.act or None)
                elif call.name == "read_around":
                    found = self._searcher.around(ReadArgs.model_validate_json(call.arguments).id)
                else:
                    messages.append(_tool_message(call, f"Unknown tool {call.name}"))
                    continue
            except ValidationError as error:
                messages.append(_tool_message(call, f"Invalid arguments: {error}"))
                continue
            passages |= {chunk.id: chunk for chunk in found}
            text = "\n\n".join(map(_show, found)) or "Nothing found. Check the act number or id."
            messages.append(_tool_message(call, text))
        return {"messages": messages, "passages": passages, "searches": searches}

    def _check(self, state: State) -> dict[str, Any]:
        call = next(c for c in state["calls"] if c.name == "submit_answer")
        try:
            submitted = SubmitArgs.model_validate_json(call.arguments)
            problems = wrong_quotes(submitted, state["passages"])
        except ValidationError as error:
            problems = [f"invalid arguments: {error}"]
        if problems:
            # Every tool call must get a reply, also the ones sent together with the answer.
            text = json.dumps({"rejected": problems}, ensure_ascii=False)
            replies = [_tool_message(c, text if c is call else "Skipped") for c in state["calls"]]
            return {"messages": replies, "corrections": 1}
        passages = state["passages"]
        citations = [
            Citation(
                act=passages[c.id].act,
                place=passages[c.id].title,
                quote=c.quote,
                url=act_url(passages[c.id].celex, state["lang"]),
            )
            for c in submitted.citations
        ]
        return {
            "result": Answer(
                answered=submitted.answered, text=submitted.answer, citations=citations
            )
        }

    def _after_check(self, state: State) -> str:
        out_of_tries = (
            state["corrections"] > MAX_CORRECTIONS or state["model_calls"] >= MAX_MODEL_CALLS
        )
        return END if state["result"] or out_of_tries else "model"
