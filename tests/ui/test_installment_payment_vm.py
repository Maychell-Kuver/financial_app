"""InstallmentPaymentViewModel: give the baixa on an installment, and undo it."""

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.creditor_support import payments_of, seed_debt
from ui.unit_of_work import unit_of_work
from ui.viewmodels.creditor_report import CreditorReportViewModel
from ui.viewmodels.installment_payment import InstallmentPaymentViewModel

SessionFactory = sessionmaker[Session]
TODAY = date(2037, 1, 20)


@pytest.fixture
def vm(session_factory: SessionFactory) -> InstallmentPaymentViewModel:
    return InstallmentPaymentViewModel(session_factory, today=lambda: TODAY)


def _open_ids(session_factory: SessionFactory) -> list[int]:
    with unit_of_work(session_factory) as session:
        rows = CreditorReportViewModel(session).report().rows
    return [i.installment_id for row in rows for i in row.installments]


def test_mark_paid_registers_the_full_amount_dated_today_by_default(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    ids = seed_debt(session_factory, months=(1, 2))

    result = vm.mark_paid(ids[0])

    assert result.ok
    [payment] = payments_of(session_factory, ids[0])
    assert (payment.amount, payment.date) == (30_000, TODAY)
    assert _open_ids(session_factory) == [ids[1]]


def test_mark_paid_accepts_a_chosen_date(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    [installment_id] = seed_debt(session_factory, months=(1,))

    vm.mark_paid(installment_id, paid_on=date(2037, 1, 5))

    assert payments_of(session_factory, installment_id)[0].date == date(2037, 1, 5)


def test_mark_paid_twice_is_rejected_without_a_second_payment(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    [installment_id] = seed_debt(session_factory, months=(1,))
    vm.mark_paid(installment_id)

    result = vm.mark_paid(installment_id)

    assert not result.ok and "já" in result.message
    assert len(payments_of(session_factory, installment_id)) == 1


def test_mark_paid_pays_only_the_remaining_balance(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    from core.domain import Payment
    from db.repositories import PaymentRepository

    [installment_id] = seed_debt(session_factory, months=(1,))
    with unit_of_work(session_factory) as session:
        PaymentRepository(session).add(
            Payment(installment_id=installment_id, date=TODAY, amount=10_000)
        )

    assert vm.mark_paid(installment_id).ok

    assert sum(p.amount for p in payments_of(session_factory, installment_id)) == 30_000


def test_unknown_installment_is_reported_with_its_id(
    vm: InstallmentPaymentViewModel,
) -> None:
    result = vm.mark_paid(9999)

    assert not result.ok and "9999" in result.message


def test_undo_removes_the_payment_and_reopens_the_installment(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    ids = seed_debt(session_factory, months=(1, 2), paid_numbers=(1,))
    assert _open_ids(session_factory) == [ids[1]]

    result = vm.undo_paid(ids[0])

    assert result.ok
    assert payments_of(session_factory, ids[0]) == []
    assert _open_ids(session_factory) == ids


def test_undo_without_a_payment_is_rejected(
    vm: InstallmentPaymentViewModel, session_factory: SessionFactory
) -> None:
    [installment_id] = seed_debt(session_factory, months=(1,))

    result = vm.undo_paid(installment_id)

    assert not result.ok and "pagamento" in result.message


def test_undo_unknown_installment_is_reported_with_its_id(
    vm: InstallmentPaymentViewModel,
) -> None:
    result = vm.undo_paid(9999)

    assert not result.ok and "9999" in result.message
