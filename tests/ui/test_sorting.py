"""Unit tests for ui.sorting: alphabetical order ignoring case and accents."""

from ui.sorting import alpha_key, sorted_alphabetically


def test_alpha_key_ignores_case() -> None:
    assert alpha_key("BETA") == alpha_key("beta")


def test_alpha_key_ignores_accents() -> None:
    assert alpha_key("Água") == alpha_key("agua")


def test_sorting_ignores_case() -> None:
    assert sorted_alphabetically(["carta", "Beta", "alfa"]) == ["alfa", "Beta", "carta"]


def test_accented_word_sorts_among_its_plain_letter() -> None:
    items = ["Banco", "ágio", "Zebra", "Água", "Abacate"]

    assert sorted_alphabetically(items) == ["Abacate", "ágio", "Água", "Banco", "Zebra"]


def test_sorting_is_stable_for_equal_keys() -> None:
    pairs = [("agua", 1), ("Água", 2), ("AGUA", 3)]

    result = sorted_alphabetically(pairs, label=lambda pair: pair[0])

    assert [number for _, number in result] == [1, 2, 3]


def test_label_function_picks_the_text_to_compare() -> None:
    items = [(2, "Zeca"), (1, "Ana")]

    assert sorted_alphabetically(items, label=lambda item: item[1]) == [(1, "Ana"), (2, "Zeca")]


def test_empty_list_stays_empty() -> None:
    assert sorted_alphabetically([]) == []


def test_input_list_is_not_mutated() -> None:
    items = ["b", "a"]

    sorted_alphabetically(items)

    assert items == ["b", "a"]
