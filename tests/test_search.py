from ecodesign.search import MODES, Searcher


def test_every_mode_finds_a_passage_by_its_words(searcher: Searcher) -> None:
    for mode in MODES:
        found = searcher.search("czcionka Gill Sans logo zawiera kadm", "pl", mode=mode)
        assert any("Gill Sans" in c.text for c in found), mode


def test_search_respects_language_and_act(searcher: Searcher) -> None:
    found = searcher.search("standby", "en", act="2023/826", limit=20)
    assert len(found) == 20
    assert {(c.lang, c.act) for c in found} == {("en", "2023/826")}
    assert searcher.search("standby", "en", act="1999/1") == []


def test_words_that_are_nowhere_do_not_break_keyword_search(searcher: Searcher) -> None:
    assert searcher.search("standby", "en", act="1999/1", mode="reranked") == []
    assert searcher.search("qqqqqq", "pl", mode="keyword") == []
    assert searcher.search("?!", "pl", mode="keyword") == []


def test_around_returns_neighbours_of_the_same_act_and_language(searcher: Searcher) -> None:
    assert [c.id for c in searcher.around("2023-826.pl.10")] == [
        f"2023-826.pl.{i}" for i in (8, 9, 10, 11, 12)
    ]
    assert [c.id for c in searcher.around("2023-826.pl.1")] == [
        f"2023-826.pl.{i}" for i in (1, 2, 3)
    ]
    assert searcher.around("unknown") == []
