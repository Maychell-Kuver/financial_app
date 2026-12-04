"""Pure tests for ``validate_category_name`` (category registration, RED phase).

Returns ``(clean_name, error)``: the trimmed name plus a pt-BR message, or
``None`` when valid. ``existing`` lists ``(id, name)`` of every category;
``editing_id`` is the category being renamed (its own name never clashes).
"""

import pytest

from ui.viewmodels.category_validation import validate_category_name

EXISTING = [(1, "Mercado"), (2, "Devem")]


def test_valid_name_is_trimmed_and_has_no_error() -> None:
    assert validate_category_name("  Pets ", EXISTING, None) == ("Pets", None)


@pytest.mark.parametrize("raw", ["", "   ", "\t"])
def test_blank_name_is_rejected(raw: str) -> None:
    clean, error = validate_category_name(raw, EXISTING, None)

    assert clean == ""
    assert error == "Informe o nome da categoria."


@pytest.mark.parametrize("raw", ["mercado", " MERCADO ", "Mercado"])
def test_duplicate_is_rejected_ignoring_case_and_spaces(raw: str) -> None:
    clean, error = validate_category_name(raw, EXISTING, None)

    assert clean == raw.strip()
    assert error == f"Já existe uma categoria chamada '{raw.strip()}'."


def test_devem_name_is_taken() -> None:
    _, error = validate_category_name("devem", EXISTING, None)

    assert error == "Já existe uma categoria chamada 'devem'."


def test_editing_keeps_its_own_name_valid() -> None:
    assert validate_category_name("mercado", EXISTING, 1) == ("mercado", None)


def test_editing_cannot_take_another_name() -> None:
    _, error = validate_category_name("Mercado", EXISTING, 2)

    assert error == "Já existe uma categoria chamada 'Mercado'."
