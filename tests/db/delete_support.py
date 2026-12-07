"""Shared setup for the delete/recurrence repository tests (test code only)."""

from sqlalchemy.orm import Session

from core.domain import Expense, Installment
from datetime import date

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)


def seed_refs(session: Session) -> dict[str, int]:
    """Create one person, category and payment method; return their ids."""
    return {
        "person_id": PersonRepository(session).add(name="Dono"),
        "category_id": CategoryRepository(session).add(name="Casa", requires_debtor=False),
        "payment_method_id": PaymentMethodRepository(session).add(name="Pix", type="pix"),
    }


def add_expense(
    session: Session, refs: dict[str, int], name: str = "Gasto", **overrides: object
) -> int:
    """Insert an expense using the seeded refs; return its id."""
    fields: dict[str, object] = {
        "name": name, "total_amount": 1_000, "ref_month": 12, "ref_year": 2026,
        "total_installments": 1, **refs, **overrides,
    }
    return ExpenseRepository(session).add(Expense(**fields)).id  # type: ignore[arg-type]


def add_installments(session: Session, expense_id: int, count: int) -> list[int]:
    """Insert ``count`` installments numbered 1..count; return their ids."""
    repo = InstallmentRepository(session)
    return [
        repo.add(
            Installment(expense_id=expense_id, number=n, amount=500 + n,
                        due_date=date(2026, 12, 10))
        ).id
        for n in range(1, count + 1)
    ]
