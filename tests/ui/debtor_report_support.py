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


def seed_plan_installment(
    session_factory: sessionmaker[Session],
    *,
    debtor: str,
    name: str,
    number: int,
    of: int,
    amount: int,
    month: int,
    year: int,
) -> None:
    """Seed installment ``number`` of a plan of ``of`` installments owed by ``debtor``.

    Only the month's installment is stored, which is all the report reads.
    """
    from core.domain import Expense, Installment

    from tests.ui.spending_support import (
        ensure_category,
        ensure_payment_method,
        ensure_person,
    )

    with unit_of_work(session_factory) as session:
        expense = ExpenseRepository(session).add(
            Expense(
                name=name,
                total_amount=amount * of,
                ref_month=month,
                ref_year=year,
                person_id=ensure_person(session, "Alice"),
                category_id=ensure_category(session, "Mercado"),
                payment_method_id=ensure_payment_method(session, "Pix", "pix"),
                total_installments=of,
                debtor_id=ensure_person(session, debtor),
            )
        )
        InstallmentRepository(session).add(
            Installment(
                expense_id=expense.id,
                number=number,
                amount=amount,
                due_date=date(year, month, 10),
                reference_month=month,
                reference_year=year,
            )
        )
