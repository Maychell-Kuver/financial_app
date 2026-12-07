"""Pure planning of an expense deletion (scope, renumbering, new totals).

``plan_deletion`` decides, without touching a database, which installments of a
plan disappear when the user deletes the one they clicked, how the survivors are
renumbered, and what the expense becomes afterwards.
"""

from datetime import date

import pytest

from core.domain import Installment
from core.services.expense_delete import DeletionPlan, plan_deletion


def _plan_of_six() -> list[Installment]:
    """Six installments of 100,00 + number * 1,00 so every amount is distinct."""
    return [
        Installment(
            expense_id=1, number=n, amount=10_000 + n * 100,
            due_date=date(2026, n + 1, 10), id=n,
        )
        for n in range(1, 7)
    ]


def _plan(clicked_id: int, scope: str) -> DeletionPlan:
    return plan_deletion(_plan_of_six(), clicked_id, scope)  # type: ignore[arg-type]


def test_only_this_deletes_just_the_clicked_installment() -> None:
    plan = _plan(3, "only_this")

    assert plan.delete_installment_ids == (3,)
    assert plan.delete_expense is False


def test_only_this_renumbers_the_following_installments() -> None:
    plan = _plan(3, "only_this")

    assert plan.renumber == ((4, 3), (5, 4), (6, 5))


def test_only_this_recalculates_count_and_total_from_the_survivors() -> None:
    plan = _plan(3, "only_this")

    assert plan.total_installments == 5
    assert plan.total_amount == sum(10_000 + n * 100 for n in (1, 2, 4, 5, 6))


def test_only_this_on_the_last_installment_renumbers_nothing() -> None:
    plan = _plan(6, "only_this")

    assert plan.delete_installment_ids == (6,)
    assert plan.renumber == ()
    assert plan.total_installments == 5


def test_this_and_following_deletes_equal_or_greater_numbers() -> None:
    plan = _plan(3, "this_and_following")

    assert plan.delete_installment_ids == (3, 4, 5, 6)
    assert plan.renumber == ()
    assert plan.total_installments == 2
    assert plan.total_amount == (10_100 + 10_200)
    assert plan.delete_expense is False


def test_this_and_following_from_the_first_deletes_the_expense() -> None:
    plan = _plan(1, "this_and_following")

    assert plan.delete_expense is True
    assert plan.delete_installment_ids == (1, 2, 3, 4, 5, 6)
    assert plan.total_installments == 0
    assert plan.total_amount == 0


def test_all_deletes_every_installment_and_the_expense() -> None:
    plan = _plan(4, "all")

    assert plan.delete_installment_ids == (1, 2, 3, 4, 5, 6)
    assert plan.delete_expense is True


def test_only_this_on_a_single_installment_expense_deletes_the_expense() -> None:
    single = [Installment(expense_id=1, number=1, amount=5_000,
                          due_date=date(2026, 11, 10), id=9)]

    plan = plan_deletion(single, 9, "only_this")

    assert plan.delete_expense is True
    assert plan.delete_installment_ids == (9,)


def test_unknown_clicked_id_raises_naming_the_value() -> None:
    with pytest.raises(ValueError, match="777"):
        plan_deletion(_plan_of_six(), 777, "only_this")


def test_unknown_scope_raises_naming_the_value() -> None:
    with pytest.raises(ValueError, match="nenhuma"):
        plan_deletion(_plan_of_six(), 3, "nenhuma")  # type: ignore[arg-type]


@pytest.mark.parametrize("clicked", range(1, 7))
def test_survivor_numbers_stay_contiguous_after_only_this(clicked: int) -> None:
    plan = _plan(clicked, "only_this")
    renumbered = dict(plan.renumber)
    survivors = [i for i in _plan_of_six() if i.id not in plan.delete_installment_ids]

    numbers = sorted(renumbered.get(i.id, i.number) for i in survivors)

    assert numbers == list(range(1, plan.total_installments + 1))
