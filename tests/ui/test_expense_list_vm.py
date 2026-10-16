"""Integration tests for ui.viewmodels.expense_list.ExpenseListViewModel.

The viewmodel lists the expenses of a period through
``ExpenseRepository.list_by_period`` and maps each one to an ``ExpenseRow``,
resolving payment-method and category labels from a ``RefLookup`` (id→name
dicts built once from the reference lists). It reads through a Session and
returns plain DTOs with no Qt or SQLAlchemy types.

Covers Requirement 8.1 (expenses for a period mapped to Row DTOs),
Requirement 8.2 (resolved labels + debtor marking) and Requirement 8.3 (an
empty period returns [] with no error). FK prerequisites and expenses are
seeded through the existing repositories.
"""

from sqlalchemy.orm import Session

from core.domain import Expense

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.dto import ExpenseRow
from ui.viewmodels.expense_list import ExpenseListViewModel, RefLookup


def _build_ref_lookup(session: Session) -> RefLookup:
    """Build the id→name lookups from the reference repositories."""
    payment_methods = {
        method_id: name
        for method_id, name, _type in PaymentMethodRepository(session).list_all()
    }
    categories = {
        category_id: name
        for category_id, name, _requires in CategoryRepository(session).list_all()
    }
    return RefLookup(payment_methods=payment_methods, categories=categories)


def _seed_expense(
    session: Session,
    *,
    name: str,
    total_amount: int,
    person_id: int,
    category_id: int,
    payment_method_id: int,
    ref_month: int,
    ref_year: int,
    total_installments: int = 1,
    debtor_id: int | None = None,
) -> None:
    """Persist one expense for a period through the repository."""
    ExpenseRepository(session).add(
        Expense(
            name=name,
            total_amount=total_amount,
            ref_month=ref_month,
            ref_year=ref_year,
            person_id=person_id,
            category_id=category_id,
            payment_method_id=payment_method_id,
            total_installments=total_installments,
            debtor_id=debtor_id,
        )
    )


def test_rows_for_period_maps_seeded_expenses_with_resolved_labels(
    session: Session,
) -> None:
    """rows_for_period returns the period's expenses as ExpenseRows."""
    person_id = PersonRepository(session).add(name="Alice")
    category_id = CategoryRepository(session).add(name="Mercado", requires_debtor=False)
    payment_method_id = PaymentMethodRepository(session).add(name="Nubank", type="card")
    _seed_expense(
        session,
        name="Compra Mercado",
        total_amount=123_456,
        person_id=person_id,
        category_id=category_id,
        payment_method_id=payment_method_id,
        ref_month=9,
        ref_year=2026,
        total_installments=12,
    )
    session.flush()

    refs = _build_ref_lookup(session)
    rows = ExpenseListViewModel(session, refs).rows_for_period(2026, 9)

    assert rows == [
        ExpenseRow(
            name="Compra Mercado",
            amount_display="R$ 1.234,56",
            payment_method_label="Nubank",
            category_label="Mercado",
            installments=12,
            is_debtor_part=False,
        )
    ]


def test_rows_for_period_marks_debtor_parts(session: Session) -> None:
    """A seeded debtor part (debtor_id set) is flagged is_debtor_part=True."""
    owner_id = PersonRepository(session).add(name="Alice")
    debtor_id = PersonRepository(session).add(name="Bob")
    category_id = CategoryRepository(session).add(
        name="Empréstimo", requires_debtor=True
    )
    payment_method_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
    _seed_expense(
        session,
        name="Dívida Bob",
        total_amount=5_000,
        person_id=owner_id,
        category_id=category_id,
        payment_method_id=payment_method_id,
        ref_month=9,
        ref_year=2026,
        debtor_id=debtor_id,
    )
    session.flush()

    refs = _build_ref_lookup(session)
    rows = ExpenseListViewModel(session, refs).rows_for_period(2026, 9)

    assert len(rows) == 1
    assert rows[0].is_debtor_part is True


def test_rows_for_period_empty_period_returns_empty_list(session: Session) -> None:
    """A period with no expenses returns [] (never None)."""
    refs = _build_ref_lookup(session)

    rows = ExpenseListViewModel(session, refs).rows_for_period(2026, 1)

    assert rows == []
