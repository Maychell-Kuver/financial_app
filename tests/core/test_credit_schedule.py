"""Bug condition exploration for the credit card competence month fix.

These tests describe the EXPECTED behavior of ``calculate_credit_schedule``
(credit-card-competence-month-fix, Property 1). On unfixed code they fail with
an ImportError because the function does not exist yet — that failure is the
counterexample that proves the bug (the due date rule ignores purchase date and
closing day, and no competence month exists).

Rule under test: the invoice closes in the purchase month when
``day <= closing_day``, else in the next month. The due month is the closing
month when ``due_day > closing_day``, else the month after it. Installment N
adds N-1 months to both the due date and the competence month.
"""

import calendar
from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from core.services.due_date import calculate_credit_schedule


def _month_add(year: int, month: int, delta: int) -> tuple[int, int]:
    """Independent oracle helper: add ``delta`` months to (year, month)."""
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def _oracle(
    purchase: date | None,
    ref: tuple[int, int],
    installments: int,
    closing_day: int,
    due_day: int,
) -> list[tuple[date, int, int]]:
    """Reference oracle: ``expectedBehavior2`` from the design (second round).

    ``ref`` is (ref_year, ref_month). Competence C of installment 1 is the
    reference month without a purchase date, the purchase month when
    ``day > closing_day``, else the previous month. Closing is C + 1 month.
    """
    if purchase is None:
        comp_base = ref
    elif purchase.day > closing_day:
        comp_base = (purchase.year, purchase.month)
    else:
        comp_base = _month_add(purchase.year, purchase.month, -1)
    due_offset = 1 if due_day > closing_day else 2
    result = []
    for n in range(installments):
        due_y, due_m = _month_add(comp_base[0], comp_base[1], due_offset + n)
        day = min(due_day, calendar.monthrange(due_y, due_m)[1])
        # Competence = due month - 1; with a purchase date and due_day <= closing_day
        # the due month is one later than comp_base + 1, so competence shifts by 1.
        comp_shift = 1 if purchase is not None and due_day <= closing_day else 0
        comp_y, comp_m = _month_add(comp_base[0], comp_base[1], n + comp_shift)
        result.append((date(due_y, due_m, day), comp_m, comp_y))
    return result


def _flatten(schedule: list) -> list[tuple[date, int, int]]:
    return [(s.due_date, s.reference_month, s.reference_year) for s in schedule]


def test_purchase_after_closing_goes_to_next_invoice() -> None:
    result = calculate_credit_schedule(date(2026, 11, 10), 11, 2026, 1, 3, 11)

    assert _flatten(result) == [(date(2026, 12, 11), 11, 2026)]


def test_purchase_before_closing_stays_in_same_month() -> None:
    result = calculate_credit_schedule(date(2026, 11, 1), 11, 2026, 1, 3, 11)

    assert _flatten(result) == [(date(2026, 11, 11), 10, 2026)]


def test_three_installments_with_due_day_not_after_closing() -> None:
    result = calculate_credit_schedule(date(2026, 11, 10), 11, 2026, 3, 25, 5)

    assert _flatten(result) == [
        (date(2026, 12, 5), 11, 2026),
        (date(2027, 1, 5), 12, 2026),
        (date(2027, 2, 5), 1, 2027),
    ]


def test_day_equal_to_closing_day_closes_in_purchase_month() -> None:
    result = calculate_credit_schedule(date(2026, 11, 3), 11, 2026, 1, 3, 11)

    assert result[0].due_date == date(2026, 11, 11)


def test_day_after_closing_day_closes_in_next_month() -> None:
    result = calculate_credit_schedule(date(2026, 11, 4), 11, 2026, 1, 3, 11)

    assert result[0].due_date == date(2026, 12, 11)


def test_due_day_equal_to_closing_day_moves_to_following_month() -> None:
    result = calculate_credit_schedule(date(2026, 11, 3), 11, 2026, 1, 10, 10)

    assert result[0].due_date == date(2026, 12, 10)


@pytest.mark.parametrize(
    ("purchase", "feb_due"),
    [(date(2027, 1, 2), date(2027, 2, 28)), (date(2028, 1, 2), date(2028, 2, 29))],
)
def test_february_clamps_due_day_31_leap_and_non_leap(
    purchase: date, feb_due: date
) -> None:
    result = calculate_credit_schedule(purchase, purchase.month, purchase.year, 2, 5, 31)

    assert [s.due_date for s in result][1] == feb_due


def test_december_purchase_rolls_over_to_next_year() -> None:
    result = calculate_credit_schedule(date(2026, 12, 20), 12, 2026, 2, 5, 10)

    assert _flatten(result) == [
        (date(2027, 1, 10), 12, 2026),
        (date(2027, 2, 10), 1, 2027),
    ]


def test_missing_purchase_date_falls_back_to_first_day_of_reference_month() -> None:
    result = calculate_credit_schedule(None, 11, 2026, 1, 3, 11)

    assert _flatten(result) == [(date(2026, 12, 11), 11, 2026)]


@pytest.mark.parametrize(
    ("kwargs", "fragment"),
    [
        ({"closing_day": 0}, "closing_day=0"),
        ({"closing_day": 32}, "closing_day=32"),
        ({"due_day": 0}, "due_day=0"),
        ({"due_day": 32}, "due_day=32"),
        ({"total_installments": 0}, "total_installments=0"),
        ({"ref_month": 13}, "ref_month=13"),
    ],
)
def test_invalid_arguments_raise_value_error_with_value_and_range(
    kwargs: dict, fragment: str
) -> None:
    args = {
        "purchase_date": date(2026, 11, 10),
        "ref_month": 11,
        "ref_year": 2026,
        "total_installments": 1,
        "closing_day": 3,
        "due_day": 11,
    }
    args.update(kwargs)

    with pytest.raises(ValueError, match=fragment) as info:
        calculate_credit_schedule(**args)

    assert "[" in str(info.value)  # accepted range is reported


@settings(max_examples=200, deadline=None)
@given(
    purchase=st.one_of(
        st.none(),
        st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 12, 31)),
    ),
    ref=st.tuples(st.integers(2000, 2100), st.integers(1, 12)),
    closing_day=st.integers(1, 31),
    due_day=st.integers(1, 31),
    installments=st.integers(1, 48),
)
def test_schedule_matches_oracle_and_due_dates_increase(
    purchase: date | None,
    ref: tuple[int, int],
    closing_day: int,
    due_day: int,
    installments: int,
) -> None:
    """**Validates: Requirements 2.1, 2.2, 2.6, 2.9, 2.10**"""
    ref_year, ref_month = (purchase.year, purchase.month) if purchase else ref
    result = calculate_credit_schedule(
        purchase, ref_month, ref_year, installments, closing_day, due_day
    )

    assert _flatten(result) == _oracle(
        purchase, (ref_year, ref_month), installments, closing_day, due_day
    )
    due_dates = [s.due_date for s in result]
    assert due_dates == sorted(set(due_dates))


# ---------------------------------------------------------------------------
# Second round (task 19.1): invoice competence rule.
# Competence of installment 1 is the purchase month when day > closing_day,
# otherwise the previous month. Due dates are unchanged from the first round.
# Without a purchase date the competence is ref_month/ref_year (no synthetic
# purchase day). On unfixed code these cases FAIL on the competence values.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("purchase", "closing_day", "due_day", "expected"),
    [
        (date(2026, 11, 10), 3, 11, (date(2026, 12, 11), 11, 2026)),
        (date(2026, 11, 2), 3, 11, (date(2026, 11, 11), 10, 2026)),
        (date(2026, 12, 3), 3, 11, (date(2026, 12, 11), 11, 2026)),
        (date(2026, 12, 4), 3, 11, (date(2027, 1, 11), 12, 2026)),
        (date(2026, 11, 1), 3, 11, (date(2026, 11, 11), 10, 2026)),
        (date(2027, 1, 15), 20, 25, (date(2027, 1, 25), 12, 2026)),
        (date(2026, 10, 31), 31, 5, (date(2026, 11, 5), 10, 2026)),
    ],
)
def test_competence_follows_invoice_rule(
    purchase: date,
    closing_day: int,
    due_day: int,
    expected: tuple[date, int, int],
) -> None:
    result = calculate_credit_schedule(
        purchase, purchase.month, purchase.year, 1, closing_day, due_day
    )

    assert _flatten(result) == [expected]


def test_multi_installment_competence_starts_in_previous_month() -> None:
    result = calculate_credit_schedule(date(2026, 11, 2), 11, 2026, 3, 3, 11)

    assert _flatten(result) == [
        (date(2026, 11, 11), 10, 2026),
        (date(2026, 12, 11), 11, 2026),
        (date(2027, 1, 11), 12, 2026),
    ]


def test_fallback_without_purchase_date_uses_reference_month_as_competence() -> None:
    result = calculate_credit_schedule(None, 11, 2026, 1, 3, 11)

    assert _flatten(result) == [(date(2026, 12, 11), 11, 2026)]


def test_fallback_without_purchase_date_works_with_closing_day_31() -> None:
    result = calculate_credit_schedule(None, 11, 2026, 1, 31, 5)

    assert _flatten(result) == [(date(2027, 1, 5), 11, 2026)]
