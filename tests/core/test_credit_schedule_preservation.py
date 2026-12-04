"""Preservation tests for defect B (invoice competence rule).

Property 2: Preservation. The competence rule changes only the competence of
purchases made on ``day <= closing_day``. Everything else must stay as in the
first round: due dates for every purchase with a date, and competence for
``day > closing_day``. The oracle below is a test-local copy of the first-round
due date rule, so it keeps pinning behavior after ``calculate_credit_schedule``
is changed.

Validates: Requirements 3.1, 3.5, 3.8
"""

import calendar
from datetime import date

from hypothesis import given
from hypothesis import strategies as st

from core.domain import Card
from core.services.due_date import calculate_credit_schedule, calculate_due_dates


def _add_months(year: int, month: int, months: int) -> tuple[int, int]:
    index = (month - 1) + months
    return year + index // 12, index % 12 + 1


def _old_rule_due_dates(
    purchase: date, total: int, closing_day: int, due_day: int
) -> list[date]:
    """First-round rule: closing month by day, due base by due_day vs closing_day."""
    closing = (purchase.year, purchase.month)
    if purchase.day > closing_day:
        closing = _add_months(*closing, 1)
    base = closing if due_day > closing_day else _add_months(*closing, 1)
    dues: list[date] = []
    for n in range(total):
        year, month = _add_months(*base, n)
        last = calendar.monthrange(year, month)[1]
        dues.append(date(year, month, min(due_day, last)))
    return dues


_purchase_dates = st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 12, 31))


@given(
    purchase=_purchase_dates,
    total=st.integers(1, 48),
    closing_day=st.integers(1, 31),
    due_day=st.integers(1, 31),
)
def test_due_dates_match_first_round_rule(
    purchase: date, total: int, closing_day: int, due_day: int
) -> None:
    result = calculate_credit_schedule(
        purchase, purchase.month, purchase.year, total, closing_day, due_day
    )
    assert [r.due_date for r in result] == _old_rule_due_dates(
        purchase, total, closing_day, due_day
    )


@given(
    purchase=_purchase_dates,
    total=st.integers(1, 48),
    closing_day=st.integers(1, 31),
    due_day=st.integers(1, 31),
)
def test_competence_is_purchase_month_when_after_closing_day(
    purchase: date, total: int, closing_day: int, due_day: int
) -> None:
    if purchase.day <= closing_day:
        return  # rule changes for these purchases in defect B
    if due_day <= closing_day:
        return  # competence is now due month - 1 (see test_credit_competence_due_month.py)
    result = calculate_credit_schedule(
        purchase, purchase.month, purchase.year, total, closing_day, due_day
    )
    expected = [
        _add_months(purchase.year, purchase.month, n) for n in range(total)
    ]
    assert [(r.reference_year, r.reference_month) for r in result] == expected


def test_example_purchase_after_closing_keeps_competence_and_due() -> None:
    result = calculate_credit_schedule(date(2026, 11, 10), 11, 2026, 1, 3, 11)
    assert result[0].due_date == date(2026, 12, 11)
    assert (result[0].reference_year, result[0].reference_month) == (2026, 11)


def test_example_three_installments_after_closing_day() -> None:
    result = calculate_credit_schedule(date(2026, 11, 10), 11, 2026, 3, 25, 5)
    assert [r.due_date for r in result] == [
        date(2026, 12, 5),
        date(2027, 1, 5),
        date(2027, 2, 5),
    ]


def test_due_date_clamps_to_february_length() -> None:
    result = calculate_credit_schedule(date(2027, 1, 20), 1, 2027, 2, 5, 31)
    assert result[0].due_date == date(2027, 2, 28)


# Non-credit schedule stays untouched by the competence rule change.
def test_non_credit_calculate_due_dates_unchanged() -> None:
    card = Card(
        payment_method_id=1, nickname="Nu", bank="Nubank", closing_day=3, due_day=11
    )
    assert calculate_due_dates(11, 2026, 2, card) == [
        date(2026, 12, 11),
        date(2027, 1, 11),
    ]
