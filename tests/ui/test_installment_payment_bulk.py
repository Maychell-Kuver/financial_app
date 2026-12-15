"""InstallmentPaymentViewModel: pay or reopen several installments at once."""

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.creditor_support import payments_of, seed_debt
from ui.dto import BulkPaymentResult
from ui.viewmodels.installment_payment import InstallmentPaymentViewModel

SessionFactory = sessionmaker[Session]
TODAY = date(2037, 1, 20)


@pytest.fixture
def vm(session_factory: SessionFactory) -> InstallmentPaymentViewModel:
    return InstallmentPaymentViewModel(session_factory, today=lambda: TODAY)


def _paid_amounts(session_factory: SessionFactory, ids: list[int]) -> list[int]:
    return [sum(p.amount for p in payments_of(session_factory, i)) for i in ids]


def test_mark_paid_many_pays_every_installment_dated_today(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    ids = seed_debt(session_factory, months=(1, 2, 3))

    result = vm.mark_paid_many(ids)

    assert result == BulkPaymentResult(ok=True, changed=3, skipped=0, message=result.message)
    assert _paid_amounts(session_factory, ids) == [30_000, 30_000, 30_000]
    assert {p.date for i in ids for p in payments_of(session_factory, i)} == {TODAY}


def test_mark_paid_many_skips_the_already_paid_ones(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    ids = seed_debt(session_factory, months=(1, 2, 3), paid_numbers=(2,))

    result = vm.mark_paid_many(ids)

    assert (result.ok, result.changed, result.skipped) == (True, 2, 1)
    assert len(payments_of(session_factory, ids[1])) == 1  # no second payment


def test_mark_paid_many_reports_the_counts_in_portuguese(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    ids = seed_debt(session_factory, months=(1, 2, 3), paid_numbers=(2,))

    result = vm.mark_paid_many(ids)

    assert result.message == "2 alteradas, 1 ignorada"


def test_singular_counts_use_the_singular_word(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    ids = seed_debt(session_factory, months=(1,))

    assert vm.mark_paid_many(ids).message == "1 alterada, 0 ignoradas"


def test_mark_paid_many_accepts_a_chosen_date(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    [installment_id] = seed_debt(session_factory, months=(1,))

    vm.mark_paid_many([installment_id], paid_on=date(2037, 1, 5))

    assert payments_of(session_factory, installment_id)[0].date == date(2037, 1, 5)


def test_empty_selection_changes_nothing(vm: InstallmentPaymentViewModel) -> None:
    result = vm.mark_paid_many([])

    assert (result.ok, result.changed, result.skipped) == (True, 0, 0)


def test_unknown_id_rolls_back_the_whole_batch(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    ids = seed_debt(session_factory, months=(1, 2))

    result = vm.mark_paid_many([ids[0], 9999, ids[1]])

    assert not result.ok and "9999" in result.message
    assert _paid_amounts(session_factory, ids) == [0, 0]


def test_undo_paid_many_reopens_the_paid_ones_and_skips_the_open(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    ids = seed_debt(session_factory, months=(1, 2, 3), paid_numbers=(1, 3))

    result = vm.undo_paid_many(ids)

    assert (result.ok, result.changed, result.skipped) == (True, 2, 1)
    assert _paid_amounts(session_factory, ids) == [0, 0, 0]


def test_undo_paid_many_unknown_id_rolls_back(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    ids = seed_debt(session_factory, months=(1,), paid_numbers=(1,))

    result = vm.undo_paid_many([ids[0], 9999])

    assert not result.ok and "9999" in result.message
    assert _paid_amounts(session_factory, ids) == [30_000]
