import pytest

from ecodesign.agent import Answer
from ecodesign.evaluate import Passage, Question, is_correct


def question(*facts: str, in_scope: bool = True) -> Question:
    passages = (Passage("2019/2021", "Artykuł 1", "x"),) if in_scope else ()
    return Question("q", "dev", "pl", "?", passages, facts)


@pytest.mark.parametrize(
    ("facts", "text", "correct"),
    [
        (("0,5|0,50",), "Najwyżej 0,50 W.", True),
        (("5|pięć",), "Pięć lat.", True),
        (("5|pięć",), "Najwyżej 0,5 W.", False),
        (("5",), "Do 15 dni.", False),
        (("5",), "Trwa 5,5 godziny.", False),
        (("5",), "Limit to 5.", True),
        (("2",), "The limit is 2,00 W.", True),
        (("2",), "The limit is 2,000 hours.", False),
        (("68", "136"), "68 mm szerokości.", False),
    ],
)
def test_facts_are_matched_as_whole_numbers_and_words(
    facts: tuple[str, ...], text: str, correct: bool
) -> None:
    assert is_correct(question(*facts), Answer(answered=True, text=text)) is correct


def test_a_question_outside_the_acts_must_be_refused() -> None:
    outside = question(in_scope=False)
    assert is_correct(outside, Answer(answered=False, text="Brak"))
    assert not is_correct(outside, Answer(answered=True, text="10 litrów"))
    assert not is_correct(question("5"), Answer(answered=False, text="5"))
