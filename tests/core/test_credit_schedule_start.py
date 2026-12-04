"""``calculate_credit_schedule`` anchored on the installment the user is at.

The date the user provides belongs to the CURRENT installment (``start_installment``),
not to installment 1. Earlier installments step back month by month, later ones
step forward, so installment ``start_installment`` lands exactly where
installment 1 lands today.
"""

from datetime import date

import pytest

from core.services.due_date import calculate_credit_schedule

PURCHASE = date(2026, 11, 10)
CLOSING_DAY = 3
DUE_DAY = 11


def _month_add(year: int, month: int, delta: int) -> tuple[int, int]:
    """Independent oracle helper: add ``delta`` months to (year, month)."""
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def test_default_start_is_installment_one() -> None:
    default = calculate_credit_schedule(PURCHASE, 11, 2026, 12, CLOSING_DAY, DUE_DAY)
    explicit = calculate_credit_schedule(
        PURCHASE, 11, 2026, 12, CLOSING_DAY, DUE_DAY, start_installment=1
    )

    assert explicit == default


def test_start_installment_lands_where_installment_one_lands_today() -> None:
    base = calculate_credit_schedule(PURCHASE, 11, 2026, 12, CLOSING_DAY, DUE_DAY)
    shifted = calculate_credit_schedule(
        PURCHASE, 11, 2026, 12, CLOSING_DAY, DUE_DAY, start_installment=4
    )

    assert shifted[3] == base[0]


def test_earlier_installments_step_back_one_month_each() -> None:
    base = calculate_credit_schedule(PURCHASE, 11, 2026, 12, CLOSING_DAY, DUE_DAY)
    shifted = calculate_credit_schedule(
        PURCHASE, 11, 2026, 12, CLOSING_DAY, DUE_DAY, start_installment=4
    )

    for index in range(3):
        year, month = _month_add(base[0].due_date.year, base[0].due_date.month, index - 3)
        assert (shifted[index].due_date.year, shifted[index].due_date.month) == (year, month)
        comp = _month_add(base[0].reference_year, base[0].reference_month, index - 3)
        assert (shifted[index].reference_year, shifted[index].reference_month) == comp


def test_competence_crosses_the_year_boundary_backwards() -> None:
    schedule = calculate_credit_schedule(
        None, 1, 2026, 6, CLOSING_DAY, DUE_DAY, start_installment=3
    )

    competences = [(s.reference_year, s.reference_month) for s in schedule]
    assert competences[:3] == [(2025, 11), (2025, 12), (2026, 1)]


@pytest.mark.parametrize("start", [0, -2])
def test_invalid_start_installment_names_the_offending_value(start: int) -> None:
    with pytest.raises(ValueError, match=f"start_installment={start}"):
        calculate_credit_schedule(
            PURCHASE, 11, 2026, 12, CLOSING_DAY, DUE_DAY, start_installment=start
        )
