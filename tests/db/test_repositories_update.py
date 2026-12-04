"""Write operations the expense edit needs: update expense/installment, drop payments."""

from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy.orm import Session

from core.domain import Expense, Installment, Payment

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PaymentRepository,
    PersonRepository,
)
from db.repositories.errors import RecordNotFoundError


@pytest.fixture
def expense(session: Session) -> Expense:
    person_id = PersonRepository(session).add(name="Alice")
    category_id = CategoryRepository(session).add(name="Mercado", requires_debtor=False)
    method_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
    return ExpenseRepository(session).add(
        Expense(
            name="Compra", total_amount=9_000, ref_month=11, ref_year=2026,
            person_id=person_id, category_id=category_id,
            payment_method_id=method_id, total_installments=2,
        )
    )


def _add_installment(session: Session, expense: Expense, number: int) -> Installment:
    return InstallmentRepository(session).add(
        Installment(
            expense_id=expense.id, number=number, amount=4_500,
            due_date=date(2026, 11, 10), reference_month=11, reference_year=2026,
        )
    )


def test_expense_update_persists_the_new_values(
    session: Session, expense: Expense
) -> None:
    repo = ExpenseRepository(session)

    repo.update(replace(expense, name="Renomeado", total_amount=12_000,
                        purchase_date=date(2026, 11, 3)))

    saved = repo.get(expense.id)
    assert (saved.name, saved.total_amount, saved.purchase_date) == (
        "Renomeado", 12_000, date(2026, 11, 3)
    )


def test_expense_update_of_a_missing_id_raises(session: Session, expense: Expense) -> None:
    with pytest.raises(RecordNotFoundError):
        ExpenseRepository(session).update(replace(expense, id=987_654))


def test_expense_update_without_id_raises(session: Session, expense: Expense) -> None:
    with pytest.raises(RecordNotFoundError):
        ExpenseRepository(session).update(replace(expense, id=None))


def test_installment_update_persists_amount_due_and_competence(
    session: Session, expense: Expense
) -> None:
    saved = _add_installment(session, expense, 1)
    repo = InstallmentRepository(session)

    repo.update(replace(saved, amount=5_000, due_date=date(2026, 12, 5),
                        reference_month=12, reference_year=2026))

    again = repo.get(saved.id)
    assert (again.amount, again.due_date, again.reference_month) == (
        5_000, date(2026, 12, 5), 12
    )


def test_installment_update_of_a_missing_id_raises(
    session: Session, expense: Expense
) -> None:
    ghost = Installment(expense_id=expense.id, number=1, amount=1,
                        due_date=date(2026, 1, 1), id=987_654)

    with pytest.raises(RecordNotFoundError):
        InstallmentRepository(session).update(ghost)


def test_delete_by_installment_removes_only_that_installments_payments(
    session: Session, expense: Expense
) -> None:
    first = _add_installment(session, expense, 1)
    second = _add_installment(session, expense, 2)
    payments = PaymentRepository(session)
    for target in (first, second):
        payments.add(Payment(installment_id=target.id, date=date(2026, 11, 10), amount=4_500))

    removed = payments.delete_by_installment(first.id)

    assert removed == 1
    assert payments.list_by_installment(first.id) == []
    assert len(payments.list_by_installment(second.id)) == 1


def test_delete_by_installment_without_payments_returns_zero(
    session: Session, expense: Expense
) -> None:
    first = _add_installment(session, expense, 1)

    assert PaymentRepository(session).delete_by_installment(first.id) == 0
