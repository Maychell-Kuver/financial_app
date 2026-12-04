"""Shared setup for the expense-edit tests (test code only).

Expenses are created through the real ``ExpenseFormViewModel.save`` so the
edit tests start from exactly what the app persists.
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PaymentRepository,
)

from tests.ui.card_support import ensure_support_refs, reset_card_tables
from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel

SessionFactory = sessionmaker[Session]
PURCHASE = date(2026, 11, 10)
DUE = date(2026, 11, 20)


@pytest.fixture
def refs(session_factory: SessionFactory) -> dict[str, int]:
    """Person, category and one payment method per type, keyed by name/type."""
    reset_card_tables(session_factory)
    person_id, category_id = ensure_support_refs(session_factory)
    ids: dict[str, int] = {"person_id": person_id, "category_id": category_id}
    with unit_of_work(session_factory) as session:
        repo = PaymentMethodRepository(session)
        for name, kind in (("Pix", "pix"), ("Dinheiro", "cash"), ("Boleto", "boleto")):
            ids[kind] = repo.add(name=name, type=kind)
    return ids


def edit_draft(
    refs: dict[str, int],
    method: str,
    *,
    name: str = "Compra",
    amount: int = 9_000,
    installments: int = 1,
    purchase_date: date | None = None,
    due: date = DUE,
    category_id: int | None = None,
    method_id: int | None = None,
) -> ExpenseDraft:
    """Draft in the shape the edit dialog sends: ``amount`` is per installment."""
    return ExpenseDraft(
        name=name,
        total_amount=amount * installments,
        ref_month=due.month,
        ref_year=due.year,
        person_id=refs["person_id"],
        category_id=category_id or refs["category_id"],
        payment_method_id=method_id or refs[method],
        payment_method_type=method,
        total_installments=installments,
        purchase_date=purchase_date,
        user_due_date=due,
        modality=None,
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=None,
        value_type="installment" if installments > 1 else "total",
    )


def create_expense(
    session_factory: SessionFactory,
    refs: dict[str, int],
    method: str,
    *,
    installments: int = 1,
    total: int = 9_000,
    purchase_date: date | None = None,
) -> int:
    """Create an expense through the real save path; return its id."""
    draft = edit_draft(
        refs, method, amount=total // installments, installments=installments,
        purchase_date=purchase_date,
    )
    draft.total_amount = total
    draft.user_due_date = None if purchase_date else DUE
    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors
    assert result.expense_id is not None
    return result.expense_id


def installment_ids(session_factory: SessionFactory, expense_id: int) -> list[int]:
    """Installment ids of an expense ordered by installment number."""
    with unit_of_work(session_factory) as session:
        found = InstallmentRepository(session).list_by_expense(expense_id)
        return [i.id for i in sorted(found, key=lambda i: i.number)]


def installment_amounts(session_factory: SessionFactory, expense_id: int) -> list[int]:
    """Installment amounts ordered by number."""
    with unit_of_work(session_factory) as session:
        found = InstallmentRepository(session).list_by_expense(expense_id)
        return [i.amount for i in sorted(found, key=lambda i: i.number)]


def paid_by_number(session_factory: SessionFactory, expense_id: int) -> list[int]:
    """Total paid per installment, ordered by installment number."""
    with unit_of_work(session_factory) as session:
        found = sorted(
            InstallmentRepository(session).list_by_expense(expense_id),
            key=lambda i: i.number,
        )
        payments = PaymentRepository(session)
        return [payments.total_paid_for_installment(i.id) for i in found]


def stored_expense(session_factory: SessionFactory, expense_id: int):
    """Re-read the expense in a fresh session."""
    with unit_of_work(session_factory) as session:
        return ExpenseRepository(session).get(expense_id)
