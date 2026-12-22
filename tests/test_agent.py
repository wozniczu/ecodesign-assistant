import json
from typing import Any

import pytest

from ecodesign.agent import MAX_CORRECTIONS, MAX_MODEL_CALLS, MAX_SEARCH_CALLS, Agent, Answer
from ecodesign.llm import Message, Reply, ToolCall
from ecodesign.search import Searcher

SEARCH = ("search", {"query": "limity poboru mocy tryb czuwania w watach", "act": "2019/2021"})
LIMITS = "2019-2021.pl.43"


def submit(quote: str, chunk_id: str = LIMITS, answered: bool = True) -> tuple[str, dict[str, Any]]:
    citations = [{"id": chunk_id, "quote": quote}] if quote else []
    return "submit_answer", {"answered": answered, "answer": "0,50 W.", "citations": citations}


class Script:
    """A language model that plays back prepared tool calls."""

    def __init__(self, *turns: Any) -> None:
        self.turns = list(turns)
        self.requests: list[list[Message]] = []
        self.tools: list[list[str]] = []

    def complete(self, messages: list[Message], tools: list[dict[str, Any]]) -> Reply:
        self.requests.append(list(messages))
        self.tools.append([tool["function"]["name"] for tool in tools])
        turn = self.turns.pop(0) if len(self.turns) > 1 else self.turns[0]
        calls = tuple(
            ToolCall(f"{len(self.requests)}-{i}", name, a if isinstance(a, str) else json.dumps(a))
            for i, (name, a) in enumerate(turn)
        )
        return Reply({"role": "assistant", "content": "", "n": len(self.requests)}, calls, 10, 1)


def ask(searcher: Searcher, script: Script) -> Answer:
    return Agent(searcher, script, "2026-12-22").ask("Ile watów w czuwaniu może mieć telewizor?")


def assert_every_call_was_answered(script: Script) -> None:
    replies = [m["tool_call_id"] for m in script.requests[-1] if m["role"] == "tool"]
    assert len(replies) == len(set(replies))


def test_a_correct_quote_is_accepted(searcher: Searcher) -> None:
    answer = ask(searcher, Script([SEARCH], [submit("Limity maksymalne |  0,30 | 0,50 | 2,00")]))
    assert answer.answered
    assert answer.citations[0].act == "2019/2021"
    assert answer.citations[0].place.startswith("ZAŁĄCZNIK II > Wymogi")
    assert answer.citations[0].url.endswith("/PL/TXT/?uri=CELEX:02019R2021-20210501")
    assert answer.searches == [SEARCH[1]["query"]]
    assert (answer.input_tokens, answer.output_tokens) == (20, 2)


def test_the_model_can_correct_an_invented_quote(searcher: Searcher) -> None:
    invented = submit("Telewizor może pobierać 0,50 W")
    script = Script([SEARCH], [invented, SEARCH], [submit("Limity maksymalne | 0,30 | 0,50")])
    assert ask(searcher, script).answered
    assert "is not an exact quote" in script.requests[2][-2]["content"]
    assert_every_call_was_answered(script)


@pytest.mark.parametrize(
    "bad",
    [
        submit("Telewizor może pobierać 0,50 W"),
        submit("Limity maksymalne", chunk_id="2019-2021.pl.999"),
        submit("0,50"),
        submit(""),
        ("submit_answer", "{not json"),
    ],
    ids=["invented", "unknown passage", "too short", "no citation", "invalid json"],
)
def test_an_answer_that_stays_wrong_is_not_shown(searcher: Searcher, bad: Any) -> None:
    script = Script([SEARCH], [bad])
    answer = ask(searcher, script)
    assert not answer.answered
    assert "0,50" not in answer.text
    assert answer.citations == []
    assert len(script.requests) == 1 + 1 + MAX_CORRECTIONS


def test_a_passage_must_be_found_before_it_is_quoted(searcher: Searcher) -> None:
    script = Script([submit("Limity maksymalne | 0,30 | 0,50 | 2,00")])
    assert not ask(searcher, script).answered


def test_the_model_may_say_that_the_acts_do_not_answer(searcher: Searcher) -> None:
    answer = ask(searcher, Script([SEARCH], [submit("", answered=False)]))
    assert not answer.answered
    assert answer.text == "0,50 W."


def test_endless_searching_stops(searcher: Searcher) -> None:
    script = Script([SEARCH])
    assert not ask(searcher, script).answered
    assert len(script.requests) == MAX_MODEL_CALLS
    assert "cannot search" in script.requests[MAX_SEARCH_CALLS][-1]["content"]
    submitting = [tools == ["submit_answer"] for tools in script.tools]
    assert submitting == [i >= MAX_SEARCH_CALLS for i in range(MAX_MODEL_CALLS)]


def test_a_late_answer_can_still_be_corrected(searcher: Searcher) -> None:
    searches = [[SEARCH]] * MAX_SEARCH_CALLS
    good = [submit("Limity maksymalne | 0,30 | 0,50")]
    script = Script(*searches, [("submit_answer", {"answer": "0,50 W."})], good)
    assert ask(searcher, script).answered


def test_tool_mistakes_are_reported_to_the_model(searcher: Searcher) -> None:
    turns = [("search", {"q": "x"}), ("delete", {}), ("read_around", {"id": "none"})]
    script = Script(turns, [], [submit("", answered=False)])
    ask(searcher, script)
    contents = [m["content"] for m in script.requests[1][-3:]]
    assert contents[0].startswith("Invalid arguments")
    assert contents[1] == "Unknown tool delete"
    assert contents[2].startswith("Nothing found")
    assert script.requests[2][-1]["content"] == "Finish by calling submit_answer."
