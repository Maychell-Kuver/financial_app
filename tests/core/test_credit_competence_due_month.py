"""Competence of a credit card installment = due month of installment 1 minus one.

The competence is the month of the salary that pays the invoice. It must hold for
every card, including those where ``due_day <= closing_day`` (closes 25, due 5).
Due dates are not under test here: they keep following the invoice closing rule.
"""

from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.services.due_date import calculate_credit_schedule


def _first(purchase: date, closing_day: int, due_day: int):
    return calculate_credit_schedule(
        purchase, purchase.month, purchase.year, 1, closing_day, due_day
    )[0]


@pytest.mark.parametrize(
    ("closing", "due", "purchase", "expected_due", "expected_competence"),
    [
        (25, 5, date(2026, 11, 24), date(2026, 12, 5), (2026, 11)),
        (25, 5, date(2026, 11, 26), date(2027, 1, 5), (2026, 12)),
        (25, 5, date(2026, 12, 4), date(2027, 1, 5), (2026, 12)),
        (3, 11, date(2026, 12, 2), date(2026, 12, 11), (2026, 11)),
        (3, 11, date(2026, 12, 4), date(2027, 1, 11), (2026, 12)),
    ],
)
def test_user_examples(
    closing: int,
    due: int,
    purchase: date,
    expected_due: date,
    expected_competence: tuple[int, int],
) -> None:
    first = _first(purchase, closing, due)

    assert first.due_date == expected_due
    assert (first.reference_year, first.reference_month) == expected_competence


def test_day_equal_to_closing_day_with_due_not_after_closing() -> None:
    first = _first(date(2026, 12, 25), 25, 5)

    assert first.due_date == date(2027, 1, 5)
    assert (first.reference_year, first.reference_month) == (2026, 12)


def test_day_after_closing_day_rolls_to_next_competence() -> None:
    first = _first(date(2026, 12, 26), 25, 5)

    assert first.due_date == date(2027, 2, 5)
    assert (first.reference_year, first.reference_month) == (2027, 1)


def test_due_equal_to_closing_day_competence_is_due_month_minus_one() -> None:
    first = _first(date(2026, 11, 3), 10, 10)

    assert first.due_date == date(2026, 12, 10)
    assert (first.reference_year, first.reference_month) == (2026, 11)


def test_three_installments_on_card_closing_25_due_5() -> None:
    result = calculate_credit_schedule(date(2026, 11, 10), 11, 2026, 3, 25, 5)

    assert [r.due_date for r in result] == [
        date(2026, 12, 5),
        date(2027, 1, 5),
        date(2027, 2, 5),
    ]
    assert [(r.reference_year, r.reference_month) for r in result] == [
        (2026, 11),
        (2026, 12),
        (2027, 1),
    ]


def test_start_installment_reanchors_competence_and_due_together() -> None:
    result = calculate_credit_schedule(
        date(2026, 12, 4), 12, 2026, 2, 25, 5, start_installment=2
    )

    assert [r.due_date for r in result] == [date(2026, 12, 5), date(2027, 1, 5)]
    assert [(r.reference_year, r.reference_month) for r in result] == [
        (2026, 11),
        (2026, 12),
    ]


def test_closing_day_31_with_due_day_5() -> None:
    first = _first(date(2026, 11, 30), 31, 5)

    assert first.due_date == date(2026, 12, 5)
    assert (first.reference_year, first.reference_month) == (2026, 11)


@given(
    purchase=st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 12, 31)),
    closing_day=st.integers(1, 31),
    due_day=st.integers(1, 31),
)
def test_competence_is_first_due_month_minus_one(
    purchase: date, closing_day: int, due_day: int
) -> None:
    first = _first(purchase, closing_day, due_day)

    closing_offset = 0 if purchase.day <= closing_day else 1
    due_offset = 0 if due_day > closing_day else 1
    total = purchase.year * 12 + (purchase.month - 1) + closing_offset + due_offset
    assert first.due_date.year * 12 + first.due_date.month - 1 == total
    competence = first.reference_year * 12 + first.reference_month - 1
    assert competence == total - 1
