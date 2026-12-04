"""Tests for ``ui.formatting.exact_centavos_to_reais_str`` (person-registration).

Covers Requirements 3.1-3.11: exact (non-rounded) pt-BR formatting of Decimal
centavos with 2 to 8 decimal places, rejection of non-finite / non-Decimal
input, and regression of the legacy ``centavos_to_reais_str``.
"""

import re
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ui.formatting import centavos_to_reais_str, exact_centavos_to_reais_str

_FORMAT_PATTERN = re.compile(r"^R\$ (-)?\d{1,3}(\.\d{3})*,(\d{2,8})$")


def _scaled_decimal(max_places: int) -> st.SearchStrategy[Decimal]:
    """Finite Decimal centavos with at most ``max_places`` fractional digits."""
    return st.builds(
        lambda units, places: Decimal(units).scaleb(-places),
        st.integers(min_value=-(10**15), max_value=10**15),
        st.integers(min_value=0, max_value=max_places),
    )


# ---------------------------------------------------------------------------
# Examples (Req 3.3 - 3.8)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("centavos", "expected"),
    [
        (Decimal("12345.6"), "R$ 123,456"),  # Req 3.3
        (Decimal("10000"), "R$ 100,00"),  # Req 3.4
        (Decimal("7777.77"), "R$ 77,7777"),  # Req 3.5
        (Decimal("123456789"), "R$ 1.234.567,89"),  # Req 3.6
        (Decimal("0"), "R$ 0,00"),  # Req 3.7
        (Decimal("-10000"), "R$ -100,00"),  # Req 3.8
    ],
)
def test_exact_format_examples(centavos: Decimal, expected: str) -> None:
    """Concrete spec examples render exactly as documented."""
    assert exact_centavos_to_reais_str(centavos) == expected


# ---------------------------------------------------------------------------
# Regression of the legacy formatter (Req 3.10)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("centavos", "expected"),
    [
        (123456, "R$ 1.234,56"),
        (5, "R$ 0,05"),
        (100, "R$ 1,00"),
        (0, "R$ 0,00"),
        (-10000, "R$ -100,00"),
    ],
)
def test_legacy_centavos_to_reais_str_unchanged(centavos: int, expected: str) -> None:
    """The integer formatter keeps its behavior (Req 3.10)."""
    assert centavos_to_reais_str(centavos) == expected


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------


# Feature: person-registration, Property 5: Formato do formatador exato
@settings(max_examples=100)
@given(value=_scaled_decimal(max_places=6))
def test_property_5_exact_format_shape(value: Decimal) -> None:
    """**Validates: Requirements 3.1, 3.2, 3.8**"""
    text = exact_centavos_to_reais_str(value)
    match = _FORMAT_PATTERN.match(text)
    assert match is not None, f"unexpected shape: {text!r}"
    decimals = match.group(3)
    assert not (len(decimals) > 2 and decimals.endswith("0")), text
    assert (match.group(1) == "-") == (value < 0), text


# Feature: person-registration, Property 6: Round-trip do formatador
@settings(max_examples=100)
@given(value=_scaled_decimal(max_places=4))
def test_property_6_round_trip(value: Decimal) -> None:
    """**Validates: Requirements 3.11**"""
    text = exact_centavos_to_reais_str(value)
    plain = text.removeprefix("R$ ").replace(".", "").replace(",", ".")
    assert Decimal(plain) == value / 100


_INVALID_VALUES = st.one_of(
    st.sampled_from(
        [Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), Decimal("-Infinity")]
    ),
    st.integers(),
    st.floats(allow_nan=True, allow_infinity=True),
    st.text(max_size=20),
)


# Feature: person-registration, Property 7: Valores não finitos ou de tipo errado
@settings(max_examples=100)
@given(value=_INVALID_VALUES)
def test_property_7_rejects_invalid_values(value: object) -> None:
    """**Validates: Requirements 3.9**"""
    with pytest.raises(ValueError) as excinfo:
        exact_centavos_to_reais_str(value)  # type: ignore[arg-type]
    assert str(value) in str(excinfo.value)
