"""Unit + property tests for ui.formatting — edge conversions.

Covers Requirements 10.3 (reais/centavos pt-BR formatting on the boundary)
and 8.4 (date DD/MM/YYYY display/parse). All functions are pure and must not
import Qt.
"""

from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ui.formatting import (
    br_to_date,
    centavos_to_reais_str,
    date_to_br,
    reais_str_to_centavos,
)

# ---------------------------------------------------------------------------
# centavos_to_reais_str (Req 10.3, 8.4)
# ---------------------------------------------------------------------------


def test_centavos_to_reais_str_thousands_separator() -> None:
    """123456 centavos renders with pt-BR grouping and comma decimals."""
    assert centavos_to_reais_str(123456) == "R$ 1.234,56"


def test_centavos_to_reais_str_below_one_real() -> None:
    """Values under one real keep a leading zero and two decimals."""
    assert centavos_to_reais_str(5) == "R$ 0,05"


def test_centavos_to_reais_str_exact_real() -> None:
    """A round number of reais still shows two decimal places."""
    assert centavos_to_reais_str(100) == "R$ 1,00"


def test_centavos_to_reais_str_zero() -> None:
    """Zero centavos renders as R$ 0,00."""
    assert centavos_to_reais_str(0) == "R$ 0,00"


def test_centavos_to_reais_str_millions() -> None:
    """Multiple grouping levels are separated by dots."""
    assert centavos_to_reais_str(123456789) == "R$ 1.234.567,89"


def test_centavos_to_reais_str_negative() -> None:
    """Negative values keep the sign ahead of the currency amount."""
    assert centavos_to_reais_str(-123456) == "R$ -1.234,56"


# ---------------------------------------------------------------------------
# reais_str_to_centavos (Req 10.3)
# ---------------------------------------------------------------------------


def test_reais_str_to_centavos_with_grouping() -> None:
    """A fully formatted value with dot grouping parses to centavos."""
    assert reais_str_to_centavos("1.234,56") == 123456


def test_reais_str_to_centavos_without_grouping() -> None:
    """Comma-decimal values without grouping also parse."""
    assert reais_str_to_centavos("1234,56") == 123456


def test_reais_str_to_centavos_with_currency_prefix() -> None:
    """A leading R$ prefix and surrounding spaces are tolerated."""
    assert reais_str_to_centavos("R$ 1.234,56") == 123456


def test_reais_str_to_centavos_integer_only() -> None:
    """An integer-only amount is treated as whole reais."""
    assert reais_str_to_centavos("10") == 1000


def test_reais_str_to_centavos_single_decimal_digit() -> None:
    """A single decimal digit is padded to two places."""
    assert reais_str_to_centavos("1,5") == 150


def test_reais_str_to_centavos_rejects_garbage_with_value_and_format() -> None:
    """Non-numeric text raises ValueError naming the value and the format."""
    with pytest.raises(ValueError) as exc:
        reais_str_to_centavos("abc")
    message = str(exc.value)
    assert "abc" in message
    assert "1.234,56" in message


def test_reais_str_to_centavos_rejects_too_many_decimals() -> None:
    """More than two decimal places is rejected with value + format."""
    with pytest.raises(ValueError) as exc:
        reais_str_to_centavos("1,234")
    message = str(exc.value)
    assert "1,234" in message
    assert "1.234,56" in message


def test_reais_str_to_centavos_rejects_empty() -> None:
    """An empty string is an error, not zero."""
    with pytest.raises(ValueError) as exc:
        reais_str_to_centavos("")
    assert "1.234,56" in str(exc.value)


# ---------------------------------------------------------------------------
# date_to_br (Req 8.4)
# ---------------------------------------------------------------------------


def test_date_to_br_zero_pads_day_and_month() -> None:
    """A single-digit day/month is zero-padded to DD/MM/YYYY."""
    assert date_to_br(date(2026, 1, 5)) == "05/01/2026"


def test_date_to_br_full_values() -> None:
    """Two-digit day/month render without extra padding."""
    assert date_to_br(date(2027, 12, 31)) == "31/12/2027"


# ---------------------------------------------------------------------------
# br_to_date (Req 8.4)
# ---------------------------------------------------------------------------


def test_br_to_date_parses_full_date() -> None:
    """A well-formed DD/MM/YYYY string parses to the matching date."""
    assert br_to_date("31/12/2027") == date(2027, 12, 31)


def test_br_to_date_parses_zero_padded() -> None:
    """Zero-padded day/month parses correctly."""
    assert br_to_date("05/01/2026") == date(2026, 1, 5)


def test_br_to_date_rejects_iso_format_with_value_and_format() -> None:
    """An ISO date is rejected with value and expected DD/MM/YYYY format."""
    with pytest.raises(ValueError) as exc:
        br_to_date("2026-01-05")
    message = str(exc.value)
    assert "2026-01-05" in message
    assert "DD/MM/YYYY" in message


def test_br_to_date_rejects_impossible_date() -> None:
    """A calendar-invalid date (Feb 30) raises with value + format."""
    with pytest.raises(ValueError) as exc:
        br_to_date("30/02/2026")
    message = str(exc.value)
    assert "30/02/2026" in message
    assert "DD/MM/YYYY" in message


def test_br_to_date_rejects_garbage() -> None:
    """Non-date text raises with value + expected format."""
    with pytest.raises(ValueError) as exc:
        br_to_date("not-a-date")
    message = str(exc.value)
    assert "not-a-date" in message
    assert "DD/MM/YYYY" in message


# ---------------------------------------------------------------------------
# Round-trip properties
# ---------------------------------------------------------------------------


@settings(max_examples=200)
@given(centavos=st.integers(min_value=0, max_value=10**12))
def test_reais_round_trip_non_negative(centavos: int) -> None:
    """centavos → reais str → centavos is the identity for non-negatives."""
    assert reais_str_to_centavos(centavos_to_reais_str(centavos)) == centavos


@settings(max_examples=200)
@given(value=st.dates(min_value=date(1900, 1, 1), max_value=date(2999, 12, 31)))
def test_date_round_trip(value: date) -> None:
    """date → DD/MM/YYYY → date is the identity for any date."""
    assert br_to_date(date_to_br(value)) == value
