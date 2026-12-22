from collections import Counter

from ecodesign.acts import ACTS, LANGS
from ecodesign.chunks import MAX_CHARS, Chunk, split_lines
from ecodesign.evaluate import load_questions
from ecodesign.terms import terms


def test_every_act_is_complete_in_both_languages(corpus: list[Chunk]) -> None:
    for act in ACTS:
        units = {
            lang: list(
                dict.fromkeys(c.unit for c in corpus if (c.act, c.lang) == (act.number, lang))
            )
            for lang in LANGS
        }
        assert len(units["pl"]) == len(units["en"]) >= 14
        assert units["pl"][0] == "Artykuł 1"
        assert units["en"][0] == "Article 1"


def test_ids_are_unique_and_chunks_fit_the_model(corpus: list[Chunk]) -> None:
    assert max(Counter(c.id for c in corpus).values()) == 1
    # A repeated table header can make a chunk a little longer.
    assert max(len(c.text) for c in corpus) < 2 * MAX_CHARS


def test_every_expected_passage_exists(corpus: list[Chunk]) -> None:
    for question in load_questions():
        for passage in question.expected:
            assert any(c.lang == question.lang and passage.matches(c) for c in corpus), question.id


def test_a_cut_table_repeats_its_header() -> None:
    rows = [f"wiersz {i} | {'x' * 300}" for i in range(6)]
    first, second = split_lines(["Tabela 1", "Nazwa | Wartość", *rows])
    assert first.startswith("Tabela 1\nNazwa | Wartość\nwiersz 0")
    assert second.startswith("Nazwa | Wartość\nwiersz 3")


def test_inflected_polish_words_share_a_term() -> None:
    assert terms("Telewizorów") == terms("telewizory") == ["telewi"]
    assert terms("łącznik 0,50 W") == ["laczni", "0.50", "w"]
