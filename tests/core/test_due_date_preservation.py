"""Preservation tests for the legacy due-date helpers (credit-card-competence-month-fix).

Property 2: Preservation. These pin the behavior observed on UNFIXED code for
``calculate_due_dates``, ``due_date_for_boleto`` and
``due_date_for_cash_or_pix_or_debit``. They must PASS before and after the fix:
the fix adds ``calculate_credit_schedule`` next to them and must not alter them.

Validates: Requirements 3.1, 3.5, 3.7
"""

import calendar
from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.domain import Card
from core.services.due_date import (
    calculate_due_dates,
    due_date_for_boleto,
    due_date_for_cash_or_pix_or_debit,
)


def _card(closing_day: int, due_day: int) -> Card:
    return Card(
        payment_method_id=1,
        nickname="Nu",
        bank="Nubank",
        closing_day=closing_day,
        due_day=due_day,
    )


def _oracle_due_dates(
    ref_month: int, ref_year: int, total: int, due_day: int
) -> list[date]:
    """Independent restatement of the observed rule: installment N = ref_month + N."""
    result: list[date] = []
    for n in range(1, total + 1):
        index = (ref_month - 1) + n
        year, month = ref_year + index // 12, index % 12 + 1
        last = calendar.monthrange(year, month)[1]
        result.append(date(year, month, min(due_day, last)))
    return result


# ---------------------------------------------------------------------------
# calculate_due_dates — observed outputs pinned as examples
# ---------------------------------------------------------------------------


def test_calculate_due_dates_first_is_month_after_reference() -> None:
    assert calculate_due_dates(9, 2026, 1, _card(3, 10)) == [date(2026, 10, 10)]


def test_calculate_due_dates_twelve_installments_end_in_next_year() -> None:
    result = calculate_due_dates(9, 2026, 12, _card(3, 10))
    assert result[0] == date(2026, 10, 10)
    assert result[-1] == date(2027, 9, 10)


def test_calculate_due_dates_ignores_closing_day() -> None:
    low = calculate_due_dates(11, 2026, 3, _card(1, 11))
    high = calculate_due_dates(11, 2026, 3, _card(28, 11))
    assert low == high == [date(2026, 12, 11), date(2027, 1, 11), date(2027, 2, 11)]


def test_calculate_due_dates_clamps_day_to_month_length() -> None:
    result = calculate_due_dates(12, 2026, 3, _card(3, 31))
    assert result == [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31)]


def test_calculate_due_dates_clamps_february_in_leap_year() -> None:
    assert calculate_due_dates(1, 2028, 1, _card(3, 31)) == [date(2028, 2, 29)]


def test_calculate_due_dates_rejects_invalid_ref_month() -> None:
    with pytest.raises(ValueError, match="ref_month=13"):
        calculate_due_dates(13, 2026, 1, _card(3, 10))


def test_calculate_due_dates_rejects_zero_installments() -> None:
    with pytest.raises(ValueError, match="total_installments=0"):
        calculate_due_dates(1, 2026, 0, _card(3, 10))


@given(
    ref_month=st.integers(1, 12),
    ref_year=st.integers(2000, 2100),
    total=st.integers(1, 48),
    closing_day=st.integers(1, 31),
    due_day=st.integers(1, 31),
)
def test_calculate_due_dates_matches_original_rule(
    ref_month: int, ref_year: int, total: int, closing_day: int, due_day: int
) -> None:
    result = calculate_due_dates(ref_month, ref_year, total, _card(closing_day, due_day))
    assert result == _oracle_due_dates(ref_month, ref_year, total, due_day)


# ---------------------------------------------------------------------------
# Non-credit helpers
# ---------------------------------------------------------------------------


@given(st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 12, 31)))
def test_boleto_passes_user_date_through(user_date: date) -> None:
    assert due_date_for_boleto(user_date) == user_date


def test_boleto_rejects_missing_date() -> None:
    with pytest.raises(ValueError, match="user_provided_date=None"):
        due_date_for_boleto(None)  # type: ignore[arg-type]


_optional_dates = st.one_of(
    st.none(), st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 12, 31))
)


@given(purchase=_optional_dates, user=_optional_dates)
def test_cash_pix_debit_prefers_purchase_then_user_date(
    purchase: date | None, user: date | None
) -> None:
    if purchase is None and user is None:
        with pytest.raises(ValueError, match="at least one must be provided"):
            due_date_for_cash_or_pix_or_debit(purchase, user)
        return
    expected = purchase if purchase is not None else user
    assert due_date_for_cash_or_pix_or_debit(purchase, user) == expected
