"""Integration tests for ExpenseFormViewModel.save (non-split path).

The viewmodel owns the transaction: it receives a ``session_factory`` by
injection and persists the expense plus its installments inside a single unit
of work (the ui is the commit owner). These tests exercise the real
repositories against a migrated temp database (fixture ``session_factory``),
seeding the FK prerequisites (person / category / payment_method) through the
existing repositories first.

Covers Requirement 6.1 (one Expense + N Installments in one transaction),
Requirement 6.2 (installment amounts sum to the total, remainder on the first)
and Requirement 6.4 (the viewmodel owns the commit). A failing validation must
return ``SaveResult(ok=False, errors=...)`` and persist nothing (Requirements
6.3 / 7.5).
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel


def _seed_prerequisites(session_factory: sessionmaker[Session]) -> tuple[int, int, int]:
    """Persist the person / category / payment_method rows the Expense FKs need.

    Returns (person_id, category_id, payment_method_id). Seeding happens in its
    own committed unit of work so the rows exist before the draft is saved.
    """
    with unit_of_work(session_factory) as session:
        person_id = PersonRepository(session).add(name="Alice")
        category_id = CategoryRepository(session).add(
            name="Mercado", requires_debtor=False
        )
        payment_method_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
    return person_id, category_id, payment_method_id


def _valid_pix_draft(
    person_id: int, category_id: int, payment_method_id: int
) -> ExpenseDraft:
    """Build a valid non-split pix draft: 3 installments, purchase_date set."""
    return ExpenseDraft(
        name="Compra Mercado",
        total_amount=10_000,  # centavos; 3x → 3334, 3333, 3333
        ref_month=9,
        ref_year=2026,
        person_id=person_id,
        category_id=category_id,
        payment_method_id=payment_method_id,
        payment_method_type="pix",
        total_installments=3,
        purchase_date=date(2026, 9, 15),
        user_due_date=None,
        modality=None,
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=None,
    )


def test_save_persists_one_expense_and_n_installments(
    session_factory: sessionmaker[Session],
) -> None:
    """A valid non-split draft persists exactly 1 Expense and N Installments."""
    person_id, category_id, payment_method_id = _seed_prerequisites(session_factory)
    draft = _valid_pix_draft(person_id, category_id, payment_method_id)

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok is True
    assert result.expense_id is not None

    with unit_of_work(session_factory) as session:
        expenses = ExpenseRepository(session).list_by_period(2026, 9)
        assert len(expenses) == 1
        saved_expense = expenses[0]
        assert saved_expense.id == result.expense_id
        assert saved_expense.name == "Compra Mercado"
        assert saved_expense.total_amount == 10_000
        assert saved_expense.group_id is None
        assert saved_expense.debtor_id is None

        installments = InstallmentRepository(session).list_by_expense(result.expense_id)
        assert len(installments) == 3


def test_save_installments_match_the_preview(
    session_factory: sessionmaker[Session],
) -> None:
    """Persisted installments carry the preview's numbers, amounts and due dates."""
    person_id, category_id, payment_method_id = _seed_prerequisites(session_factory)
    draft = _valid_pix_draft(person_id, category_id, payment_method_id)

    vm = ExpenseFormViewModel(session_factory)
    preview = vm.build_preview(draft, draft.card)
    result = vm.save(draft)

    with unit_of_work(session_factory) as session:
        installments = InstallmentRepository(session).list_by_expense(result.expense_id)

    by_number = {inst.number: inst for inst in installments}
    assert sorted(by_number) == [1, 2, 3]
    assert sum(inst.amount for inst in installments) == 10_000
    for line in preview.lines:
        persisted = by_number[line.number]
        assert persisted.amount == line.amount_centavos
        assert persisted.due_date == line.due_date


def test_save_invalid_draft_returns_errors_and_persists_nothing(
    session_factory: sessionmaker[Session],
) -> None:
    """An invalid draft (empty name) returns ok=False and writes nothing."""
    person_id, category_id, payment_method_id = _seed_prerequisites(session_factory)
    draft = _valid_pix_draft(person_id, category_id, payment_method_id)
    draft.name = "   "  # whitespace-only name fails validation

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok is False
    assert result.expense_id is None
    assert result.errors

    with unit_of_work(session_factory) as session:
        assert ExpenseRepository(session).list_by_period(2026, 9) == []
