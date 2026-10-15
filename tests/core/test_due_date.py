"""Unit tests for DueDateService — credit card due date calculation.

Covers Requirements 4.1, 4.2, 4.3.
"""

from datetime import date

from core.services.due_date import calculate_due_dates

# conftest.py factories are plain functions, imported directly
from tests.conftest import make_card


def test_credit_card_single_installment_september() -> None:
    """Single installment in September → due in October of the same year.

    Req 4.1: first due date is the month following ref_month.
    """
    card = make_card(due_day=10)
    result = calculate_due_dates(ref_month=9, ref_year=2026, total_installments=1, card=card)
    assert result == [date(2026, 10, 10)]


def test_credit_card_12_installments_september() -> None:
    """12 installments starting September 2026: first Oct 2026, last Sep 2027.

    Req 4.2: each subsequent installment advances by one month.
    """
    card = make_card(due_day=10)
    result = calculate_due_dates(ref_month=9, ref_year=2026, total_installments=12, card=card)
    assert len(result) == 12
    assert result[0] == date(2026, 10, 10)
    assert result[11] == date(2027, 9, 10)


def test_credit_card_single_installment_december_rolls_to_january() -> None:
    """Single installment in December → due January of the following year.

    Req 4.3: month rollover from December (ref_month=12) advances to January.
    """
    card = make_card(due_day=10)
    result = calculate_due_dates(ref_month=12, ref_year=2026, total_installments=1, card=card)
    assert result == [date(2027, 1, 10)]

# ---------------------------------------------------------------------------
# Additional tests — Requirements 4.4, 4.7, 5.1–5.5
# ---------------------------------------------------------------------------

import pytest

from core.services.due_date import due_date_for_boleto, due_date_for_cash_or_pix_or_debit


# --- Boleto tests (Req 5.1, 5.2) ---

def test_boleto_returns_user_date() -> None:
    """Boleto due date is exactly the date the user provided.

    Req 5.1: boleto passes the user-supplied date through unchanged.
    """
    assert due_date_for_boleto(date(2026, 11, 15)) == date(2026, 11, 15)


def test_boleto_raises_on_none() -> None:
    """Boleto raises ValueError when no date is provided.

    Req 5.2: a missing boleto date is a hard error.
    """
    with pytest.raises(ValueError):
        due_date_for_boleto(None)


# --- Cash / PIX / debit tests (Req 5.3, 5.4, 5.5) ---

def test_pix_uses_purchase_date() -> None:
    """PIX due date equals the purchase date when one is available.

    Req 5.3: purchase_date takes priority over user_provided_date.
    """
    result = due_date_for_cash_or_pix_or_debit(date(2026, 10, 1), date(2026, 10, 5))
    assert result == date(2026, 10, 1)


def test_debit_falls_back_to_user_date_when_no_purchase_date() -> None:
    """Debit falls back to user_provided_date when purchase_date is absent.

    Req 5.4: user_provided_date is used when purchase_date is None.
    """
    result = due_date_for_cash_or_pix_or_debit(None, date(2026, 10, 5))
    assert result == date(2026, 10, 5)


def test_debit_raises_when_both_dates_missing() -> None:
    """Raises ValueError when both purchase_date and user_provided_date are None.

    Req 5.5: at least one date must be provided.
    """
    with pytest.raises(ValueError):
        due_date_for_cash_or_pix_or_debit(None, None)


# --- Credit card edge cases (Req 4.4, 4.7) ---

def test_credit_card_november_plus_3_installments_rolls_year() -> None:
    """3 installments starting November 2026 cross into 2027.

    Req 4.4: year rollover is handled correctly across multiple installments.
    """
    card = make_card(due_day=10)
    result = calculate_due_dates(ref_month=11, ref_year=2026, total_installments=3, card=card)
    assert result == [date(2026, 12, 10), date(2027, 1, 10), date(2027, 2, 10)]


def test_due_day_31_clamps_in_february() -> None:
    """due_day=31 is clamped to the last day of February (28 in 2026).

    Req 4.7: due_day is clamped to the actual last day of the target month.
    """
    card = make_card(due_day=31)
    result = calculate_due_dates(ref_month=1, ref_year=2026, total_installments=1, card=card)
    assert result == [date(2026, 2, 28)]


def test_invalid_ref_month_raises() -> None:
    """ref_month=13 is rejected with a ValueError.

    Req 4.4: invalid ref_month values are caught before any date arithmetic.
    """
    card = make_card()
    with pytest.raises(ValueError):
        calculate_due_dates(ref_month=13, ref_year=2026, total_installments=1, card=card)


# ---------------------------------------------------------------------------
# Property-based tests — Tasks 9.3, 9.4, 9.5
# ---------------------------------------------------------------------------

from hypothesis import given, settings
from hypothesis import strategies as st


# Feature: tdd-core-financialapp, Property 3: list length == total_installments
@settings(max_examples=200)
@given(
    ref_month=st.integers(min_value=1, max_value=12),
    ref_year=st.integers(min_value=2000, max_value=2100),
    total_installments=st.integers(min_value=1, max_value=60),
    due_day=st.integers(min_value=1, max_value=31),
)
def test_due_date_list_length_equals_total_installments(ref_month, ref_year, total_installments, due_day):
    """Property 3: len(calculate_due_dates(...)) equals total_installments for all valid inputs.

    Validates: Requirements 4.6
    """
    card = make_card(due_day=due_day)
    result = calculate_due_dates(ref_month, ref_year, total_installments, card)
    assert len(result) == total_installments


# Feature: tdd-core-financialapp, Property 4: all due dates strictly after ref month start
@settings(max_examples=200)
@given(
    ref_month=st.integers(min_value=1, max_value=12),
    ref_year=st.integers(min_value=2000, max_value=2100),
    total_installments=st.integers(min_value=1, max_value=60),
    due_day=st.integers(min_value=1, max_value=31),
)
def test_all_due_dates_strictly_after_ref_month_start(ref_month, ref_year, total_installments, due_day):
    """Property 4: every due date is strictly after date(ref_year, ref_month, 1).

    Validates: Requirements 4.5
    """
    card = make_card(due_day=due_day)
    ref_start = date(ref_year, ref_month, 1)
    result = calculate_due_dates(ref_month, ref_year, total_installments, card)
    for d in result:
        assert d > ref_start


# Feature: tdd-core-financialapp, Property 5: boleto identity
@given(d=st.dates())
@settings(max_examples=200)
def test_boleto_identity(d):
    """Property 5: due_date_for_boleto(d) returns d unchanged for any date.

    Validates: Requirements 5.6
    """
    from core.services.due_date import due_date_for_boleto
    assert due_date_for_boleto(d) == d
