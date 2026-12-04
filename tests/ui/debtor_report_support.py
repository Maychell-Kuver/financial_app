"""Seed helpers for the per-debtor report tests (setup only, no assertions)."""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Payment

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentRepository,
)

from ui.unit_of_work import unit_of_work


def pay_installment(
    session_factory: sessionmaker[Session],
    *,
    year: int,
    month: int,
    expense_name: str,
    amount: int,
) -> None:
    """Register one payment of ``amount`` centavos on the month's installment
    of the expense called ``expense_name`` (names must be unique per test).
    """
    with unit_of_work(session_factory) as session:
        installments = InstallmentRepository(session).list_by_reference_period(
            year, month
        )
        ids = list({inst.expense_id for inst in installments})
        expenses = ExpenseRepository(session).list_by_ids(ids)
        for inst in installments:
            if expenses[inst.expense_id].name != expense_name:
                continue
            PaymentRepository(session).add(
                Payment(installment_id=inst.id, date=date(year, month, 11), amount=amount)
            )
            return
    raise AssertionError(f"expense {expense_name!r} not found in {year}-{month:02d}")
