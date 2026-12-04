"""Pure planning of an installment edit (scope, protection, totals, dates).

``plan_installment_edit`` decides, without touching a database, which
installments change when the user edits the clicked one.
"""

from datetime import date

import pytest

from core.domain import Installment
from core.services.expense_edit import EditPlan, plan_installment_edit


def _plan_of_six() -> list[Installment]:
    """Six boleto-like installments of 100,00 due on the 10th, Nov/2026 on."""
    dues = [date(2026, 11, 10), date(2026, 12, 10), date(2027, 1, 10),
            date(2027, 2, 10), date(2027, 3, 10), date(2027, 4, 10)]
    return [
        Installment(
            expense_id=1, number=i + 1, amount=10_000, due_date=due, id=i + 1,
            reference_month=due.month, reference_year=due.year,
        )
        for i, due in enumerate(dues)
    ]


def _plan(
    *,
    clicked_id: int = 3,
    amount: int = 10_000,
    due: date = date(2027, 1, 10),
    scope: str = "only_this",
    protected: frozenset[int] = frozenset(),
    follow_due_month: bool = False,
) -> EditPlan:
    return plan_installment_edit(
        _plan_of_six(),
        clicked_id=clicked_id,
        new_amount=amount,
        new_due_date=due,
        scope=scope,  # type: ignore[arg-type]
        protected_ids=protected,
        total_amount=60_000,
        follow_due_month=follow_due_month,
    )


def test_nothing_changed_yields_an_empty_plan() -> None:
    plan = _plan()

    assert plan.changes == ()
    assert plan.skipped_numbers == ()
    assert plan.total_amount == 60_000


def test_only_this_changes_just_the_clicked_amount() -> None:
    plan = _plan(amount=15_000)

    assert [(c.number, c.amount) for c in plan.changes] == [(3, 15_000)]
    assert plan.total_amount == 65_000


def test_this_and_following_applies_to_equal_or_greater_numbers() -> None:
    plan = _plan(amount=12_000, scope="this_and_following")

    assert [(c.number, c.amount) for c in plan.changes] == [
        (3, 12_000), (4, 12_000), (5, 12_000), (6, 12_000),
    ]
    assert plan.total_amount == 60_000 + 4 * 2_000


def test_lower_amount_lowers_the_total() -> None:
    plan = _plan(amount=9_000, scope="this_and_following", clicked_id=5)

    assert plan.total_amount == 60_000 - 2 * 1_000


def test_protected_installments_are_skipped_and_reported() -> None:
    plan = _plan(amount=12_000, scope="this_and_following", protected=frozenset({4}))

    assert [c.number for c in plan.changes] == [3, 5, 6]
    assert plan.skipped_numbers == (4,)
    assert plan.total_amount == 60_000 + 3 * 2_000


def test_protected_installment_without_a_change_is_not_reported() -> None:
    plan = _plan(amount=10_000, scope="this_and_following", protected=frozenset({4}))

    assert plan.skipped_numbers == ()


def test_clicked_protected_only_this_changes_nothing() -> None:
    plan = _plan(amount=15_000, protected=frozenset({3}))

    assert plan.changes == ()
    assert plan.skipped_numbers == (3,)
    assert plan.total_amount == 60_000


def test_only_this_due_date_leaves_the_others_alone() -> None:
    plan = _plan(due=date(2027, 1, 15))

    assert [(c.number, c.due_date) for c in plan.changes] == [(3, date(2027, 1, 15))]


def test_this_and_following_due_date_advances_month_by_month() -> None:
    plan = _plan(due=date(2027, 1, 20), scope="this_and_following")

    assert [(c.number, c.due_date) for c in plan.changes] == [
        (3, date(2027, 1, 20)),
        (4, date(2027, 2, 20)),
        (5, date(2027, 3, 20)),
        (6, date(2027, 4, 20)),
    ]


def test_following_due_dates_cap_the_day_at_28() -> None:
    plan = _plan(due=date(2027, 1, 31), scope="this_and_following")

    assert [c.due_date for c in plan.changes] == [
        date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 28), date(2027, 4, 28),
    ]


def test_amount_only_change_keeps_the_original_due_dates() -> None:
    plan = _plan(amount=12_000, scope="this_and_following")

    assert [c.due_date for c in plan.changes] == [
        date(2027, 1, 10), date(2027, 2, 10), date(2027, 3, 10), date(2027, 4, 10),
    ]


def test_competence_follows_the_due_month_for_non_credit() -> None:
    plan = _plan(due=date(2027, 2, 5), follow_due_month=True)

    change = plan.changes[0]
    assert (change.reference_month, change.reference_year) == (2, 2027)


def test_competence_is_kept_for_credit() -> None:
    plan = _plan(due=date(2027, 2, 5), follow_due_month=False)

    change = plan.changes[0]
    assert (change.reference_month, change.reference_year) == (1, 2027)


def test_competence_is_kept_when_only_the_amount_changes() -> None:
    plan = _plan(amount=11_000, follow_due_month=True)

    change = plan.changes[0]
    assert (change.reference_month, change.reference_year) == (1, 2027)


def test_unknown_clicked_installment_names_the_value() -> None:
    with pytest.raises(ValueError, match="999"):
        _plan(clicked_id=999)
