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


def _twelve_part_draft(
    ids: tuple[int, int, int],
    total_amount: int,
    current_installment: int,
    value_type: str = "total",
) -> ExpenseDraft:
    """Build a valid 12-installment pix draft for the in-progress scenarios."""
    draft = _valid_pix_draft(*ids)
    draft.total_amount = total_amount
    draft.total_installments = 12
    draft.current_installment = current_installment
    draft.value_type = value_type  # type: ignore[assignment]
    return draft


def _saved_installments(
    session_factory: sessionmaker[Session], expense_id: int | None
) -> list:
    """Read back the persisted installments of one expense."""
    with unit_of_work(session_factory) as session:
        return list(InstallmentRepository(session).list_by_expense(expense_id))


def test_save_current_installment_one_persists_all_parts(
    session_factory: sessionmaker[Session],
) -> None:
    """current_installment=1 keeps today's behavior: all M installments (Req 8.4)."""
    ids = _seed_prerequisites(session_factory)
    draft = _twelve_part_draft(ids, 120_000, current_installment=1)

    result = ExpenseFormViewModel(session_factory).save(draft)

    installments = _saved_installments(session_factory, result.expense_id)
    assert sorted(i.number for i in installments) == list(range(1, 13))


def test_save_from_fifth_persists_every_installment_with_original_numbers(
    session_factory: sessionmaker[Session],
) -> None:
    """current_installment=5 of 12 stores 1..12 (earlier ones paid), plan due dates.

    Contract change: the earlier installments (1..4) used to be skipped.
    """
    ids = _seed_prerequisites(session_factory)
    draft = _twelve_part_draft(ids, 120_000, current_installment=5)

    vm = ExpenseFormViewModel(session_factory)
    preview = vm.build_preview(draft, draft.card)
    result = vm.save(draft)

    installments = _saved_installments(session_factory, result.expense_id)
    assert sorted(i.number for i in installments) == list(range(1, 13))
    plan = {line.number: line for line in preview.lines}
    for inst in installments:
        assert inst.due_date == plan[inst.number].due_date
        assert inst.amount == plan[inst.number].amount_centavos


def test_save_from_fifth_keeps_full_total_and_installment_count(
    session_factory: sessionmaker[Session],
) -> None:
    """Expense stores the full total and total_installments=12 (Req 7.3)."""
    ids = _seed_prerequisites(session_factory)
    draft = _twelve_part_draft(ids, 120_000, current_installment=5)

    result = ExpenseFormViewModel(session_factory).save(draft)

    with unit_of_work(session_factory) as session:
        saved = ExpenseRepository(session).list_by_period(2026, 9)[0]
    assert saved.id == result.expense_id
    assert saved.total_amount == 120_000
    assert saved.total_installments == 12


def test_save_installment_value_type_persists_equal_amounts(
    session_factory: sessionmaker[Session],
) -> None:
    """value_type=installment (total = valor × M) persists all-equal amounts."""
    ids = _seed_prerequisites(session_factory)
    draft = _twelve_part_draft(ids, 10_000 * 12, 5, value_type="installment")

    result = ExpenseFormViewModel(session_factory).save(draft)

    installments = _saved_installments(session_factory, result.expense_id)
    assert {i.amount for i in installments} == {10_000}
    assert len(installments) == 12  # contract change: was 8 (5..12 only)


def test_save_total_value_type_puts_remainder_on_plan_first_installment(
    session_factory: sessionmaker[Session],
) -> None:
    """value_type=total follows split_centavos; the remainder sits on parcel 1.

    Contract change: starting at 5, parcel 1 is now persisted (as paid history),
    so it is the one carrying the remainder and the others carry the base.
    """
    ids = _seed_prerequisites(session_factory)
    draft = _twelve_part_draft(ids, 100_001, current_installment=5)

    result = ExpenseFormViewModel(session_factory).save(draft)

    by_number = {
        i.number: i.amount
        for i in _saved_installments(session_factory, result.expense_id)
    }
    assert {a for n, a in by_number.items() if n > 1} == {100_001 // 12}
    assert by_number[1] == 100_001 - 11 * (100_001 // 12)
