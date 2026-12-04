"""Shared setup for the rateio (shared bill) tests (test code only).

People follow the user's example: Maychell is the member (owner), Richard and
Sueli are debtors. Expenses are created through the real
``ExpenseFormViewModel.save`` so the tests start from what the app persists.
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
)

from tests.ui.person_support import seed_person
from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel

SessionFactory = sessionmaker[Session]
PURCHASE = date(2026, 12, 10)


def seed_rateio_refs(session_factory: SessionFactory) -> dict[str, int]:
    """Seed Maychell (member), Richard/Sueli (debtors), a category and methods."""
    ids = {
        "maychell": seed_person(session_factory, "Maychell", type="member"),
        "richard": seed_person(session_factory, "Richard", type="debtor"),
        "sueli": seed_person(session_factory, "Sueli", type="debtor"),
    }
    with unit_of_work(session_factory) as session:
        ids["category"] = CategoryRepository(session).add(
            name="Casa", requires_debtor=False
        )
        ids["category2"] = CategoryRepository(session).add(
            name="Viagem", requires_debtor=False
        )
        methods = PaymentMethodRepository(session)
        ids["pix"] = methods.add(name="Pix", type="pix")
        ids["boleto"] = methods.add(name="Boleto", type="boleto")
        ids["boleto2"] = methods.add(name="Boleto 2", type="boleto")
    return ids


def rateio_draft(
    refs: dict[str, int],
    *,
    debtors: list[str],
    include_owner: bool = True,
    name: str = "Conta de luz",
    total: int = 9_000,
    installments: int = 1,
    method: str = "pix",
    value_type: str = "total",
) -> ExpenseDraft:
    """A split draft; ``debtors`` are keys of ``refs`` (e.g. ``["richard"]``)."""
    return ExpenseDraft(
        name=name,
        total_amount=total,
        ref_month=PURCHASE.month,
        ref_year=PURCHASE.year,
        person_id=refs["maychell"],
        category_id=refs["category"],
        payment_method_id=refs[method],
        payment_method_type=method,
        total_installments=installments,
        purchase_date=PURCHASE,
        user_due_date=PURCHASE if method == "boleto" else None,
        modality=None,
        debtor_id=None,
        split=True,
        split_debtor_ids=[refs[key] for key in debtors],
        split_include_owner=include_owner,
        card=None,
        value_type=value_type,  # type: ignore[arg-type]
    )


def save_rateio(session_factory: SessionFactory, draft: ExpenseDraft) -> int:
    """Save through the real viewmodel; return the returned expense id."""
    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors
    assert result.expense_id is not None
    return result.expense_id


def expenses_of(session_factory: SessionFactory, year: int = 2026, month: int = 12):
    """Expenses of a reference month ordered by id."""
    with unit_of_work(session_factory) as session:
        found = ExpenseRepository(session).list_by_period(year, month)
        return sorted(found, key=lambda e: e.id)


def installments_of(session_factory: SessionFactory, expense_id: int):
    """Installments of an expense ordered by number."""
    with unit_of_work(session_factory) as session:
        found = InstallmentRepository(session).list_by_expense(expense_id)
        return sorted(found, key=lambda i: i.number)
