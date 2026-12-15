"""Unit conversion for expense items: KG/G, L/ML and UN to a base quantity.

The base quantity is an integer in grams, millilitres or units, so 0,5 KG and
500 g are stored as the same value (500).
"""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from core.services.units import (
    base_unit,
    format_quantity,
    to_base_quantity,
    unit_family,
)


@pytest.mark.parametrize(
    ("text", "unit", "expected"),
    [
        ("0,5", "KG", 500),
        ("500", "G", 500),
        ("5", "KG", 5000),
        ("6", "UN", 6),
        ("1,5", "L", 1500),
        ("250", "ML", 250),
        ("1.250", "G", 1250),
        ("0,5", "kg", 500),
        (" 2 ", "Kg", 2000),
    ],
)
def test_to_base_quantity_converts_to_the_base_unit(
    text: str, unit: str, expected: int
) -> None:
    assert to_base_quantity(text, unit) == expected


def test_half_a_kilo_and_five_hundred_grams_are_the_same_quantity() -> None:
    assert to_base_quantity("0,5", "KG") == to_base_quantity("500", "G")


@pytest.mark.parametrize(
    ("text", "unit"),
    [
        ("0,0005", "KG"),  # half a gram: not representable in the base unit
        ("1,5", "UN"),  # a fraction of a unit
        ("abc", "KG"),
        ("", "G"),
        ("0", "KG"),
        ("-1", "UN"),
    ],
)
def test_to_base_quantity_rejects_invalid_quantities(text: str, unit: str) -> None:
    with pytest.raises(ValueError, match="Quantidade inválida"):
        to_base_quantity(text, unit)


def test_to_base_quantity_names_an_unknown_unit() -> None:
    with pytest.raises(ValueError, match="'XX'"):
        to_base_quantity("1", "XX")


@pytest.mark.parametrize(
    ("unit", "family"),
    [("KG", "mass"), ("G", "mass"), ("L", "volume"), ("ML", "volume"), ("UN", "count")],
)
def test_unit_family(unit: str, family: str) -> None:
    assert unit_family(unit) == family


def test_unit_family_is_case_insensitive() -> None:
    assert unit_family("kg") == "mass"


def test_unit_family_rejects_an_unknown_unit() -> None:
    with pytest.raises(ValueError, match="'XX'"):
        unit_family("XX")


@pytest.mark.parametrize(
    ("family", "unit"), [("mass", "G"), ("volume", "ML"), ("count", "UN")]
)
def test_base_unit_of_each_family(family: str, unit: str) -> None:
    assert base_unit(family) == unit


@pytest.mark.parametrize(
    ("quantity", "unit", "expected"),
    [
        (500, "KG", "0,5"),
        (5000, "KG", "5"),
        (1250, "KG", "1,25"),
        (500, "G", "500"),
        (1500, "L", "1,5"),
        (6, "UN", "6"),
    ],
)
def test_format_quantity_shows_the_base_quantity_in_the_unit(
    quantity: int, unit: str, expected: str
) -> None:
    assert format_quantity(quantity, unit) == expected


@settings(max_examples=100)
@given(
    quantity=st.integers(min_value=1, max_value=5_000_000),
    unit=st.sampled_from(["KG", "G", "L", "ML", "UN"]),
)
def test_format_then_parse_returns_the_same_base_quantity(
    quantity: int, unit: str
) -> None:
    assert to_base_quantity(format_quantity(quantity, unit), unit) == quantity
