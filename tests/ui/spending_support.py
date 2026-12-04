"""Seed helpers shared by the category-spending / reports tests.

Setup only (no assertions). Shared references (person, category, payment
method) are UNIQUE by name, so each helper looks the row up first and inserts
it once; seeding several expenses in one database is therefore safe.
"""

from datetime import date
from typing import Literal

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Expense, Installment

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.unit_of_work import unit_of_work


def ensure_person(session: Session, name: str) -> int:
    """Return the id of the person named ``name``, inserting it once."""
    repo = PersonRepository(session)
    for person_id, existing in repo.list_with_ids():
        if existing == name:
            return person_id
    return repo.add(name=name)


def ensure_category(session: Session, name: str) -> int:
    """Return the id of the category named ``name``, inserting it once."""
    repo = CategoryRepository(session)
    for category_id, existing, _requires_debtor in repo.list_all():
        if existing == name:
            return category_id
    return repo.add(name=name, requires_debtor=False)


def ensure_payment_method(session: Session, name: str, type: str) -> int:
    """Return the id of the payment method named ``name``, inserting it once."""
    repo = PaymentMethodRepository(session)
    for method_id, existing, _type in repo.list_all():
        if existing == name:
            return method_id
    return repo.add(name=name, type=type)


def seed_spending(
    session_factory: sessionmaker[Session],
    *,
    category: str,
    amount: int,
    ref_month: int,
    ref_year: int,
    debtor: str | None = None,
    name: str = "Gasto",
    method: tuple[str, str] = ("Pix", "pix"),
    modality: Literal["credit", "debit"] | None = None,
) -> None:
    """Seed one expense with one installment of ``amount`` centavos.

    The installment competence is (ref_month, ref_year). ``debtor`` names the
    person owing the expense (a debtor part); None means the owner's own part.
    ``method`` is the (name, type) of the payment method; an existing one with
    that name (e.g. a seeded Vale) is reused. ``modality`` ('credit'/'debit')
    is stored on the expense as-is; None keeps the previous behavior.
    """
    with unit_of_work(session_factory) as session:
        owner_id = ensure_person(session, "Alice")
        debtor_id = ensure_person(session, debtor) if debtor else None
        category_id = ensure_category(session, category)
        method_id = ensure_payment_method(session, *method)
        expense = ExpenseRepository(session).add(
            Expense(
                name=name,
                total_amount=amount,
                ref_month=ref_month,
                ref_year=ref_year,
                person_id=owner_id,
                category_id=category_id,
                payment_method_id=method_id,
                total_installments=1,
                debtor_id=debtor_id,
                modality=modality,
            )
        )
        InstallmentRepository(session).add(
            Installment(
                expense_id=expense.id,
                number=1,
                amount=amount,
                due_date=date(ref_year, ref_month, 10),
                reference_month=ref_month,
                reference_year=ref_year,
            )
        )
