"""Expense form with a creditor: the 'Dívida com pessoa' payment method.

R$ 300 per installment to Matheus, due on the 11th, installment 3 of 10: the
form needs a creditor and a due date, installments 1-2 are born paid (history),
3-10 stay open, and a draft of another method never stores a creditor.
"""

from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PaymentRepository,
)
from tests.ui.creditor_support import person_debt_method_id, seed_creditor
from tests.ui.person_support import reset_person_tables, seed_person
from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel, compute_visibility

SessionFactory = sessionmaker[Session]
FIRST_DUE = date(2037, 1, 11)


def test_person_debt_shows_creditor_and_not_modality() -> None:
    visibility = compute_visibility("person_debt", False)

    assert visibility.show_creditor is True
    assert visibility.show_modality is False


@pytest.mark.parametrize("kind", ["card", "pix", "boleto", "cash", "voucher"])
def test_other_methods_hide_creditor(kind: str) -> None:
    assert compute_visibility(kind, False).show_creditor is False


def test_person_debt_keeps_installment_fields_visible() -> None:
    visibility = compute_visibility("person_debt", False, total_installments=10)

    assert visibility.show_installments and visibility.show_current_installment
    assert visibility.show_value_type


@pytest.fixture
def refs(session_factory: SessionFactory) -> dict[str, int]:
    reset_person_tables(session_factory)
    owner = seed_person(session_factory, "Dono", type="member")
    other_owner = seed_person(session_factory, "Outro dono", type="member")
    creditor = seed_creditor(session_factory, "Matheus", "Pix: 123")
    with unit_of_work(session_factory) as session:
        category = CategoryRepository(session).add(name="Mobilidade (credor)", requires_debtor=False)
        pix = PaymentMethodRepository(session).add(name="Pix (credor)", type="pix")
    return {
        "owner": owner, "other_owner": other_owner, "creditor": creditor,
        "category": category, "debt": person_debt_method_id(session_factory), "pix": pix,
    }


def _draft(refs: dict[str, int], **changes: object) -> ExpenseDraft:
    draft = ExpenseDraft(
        name="Moto", total_amount=300_000, ref_month=1, ref_year=2037,
        person_id=refs["owner"], category_id=refs["category"],
        payment_method_id=refs["debt"], payment_method_type="person_debt",
        total_installments=10, purchase_date=None, user_due_date=FIRST_DUE,
        modality=None, debtor_id=None, split=False, split_debtor_ids=[], card=None,
        current_installment=3, creditor_id=refs["creditor"],
    )
    return replace(draft, **changes)  # type: ignore[arg-type]


def test_valid_debt_draft_has_no_errors(refs: dict[str, int]) -> None:
    assert ExpenseFormViewModel().validate(_draft(refs)) == []


def test_missing_creditor_is_rejected(refs: dict[str, int]) -> None:
    errors = ExpenseFormViewModel().validate(_draft(refs, creditor_id=None))

    assert any("Credor" in e for e in errors)


def test_missing_due_date_is_rejected(refs: dict[str, int]) -> None:
    errors = ExpenseFormViewModel().validate(_draft(refs, user_due_date=None))

    assert any("vencimento" in e for e in errors)


def test_purchase_date_alone_does_not_replace_the_due_date(refs: dict[str, int]) -> None:
    draft = _draft(refs, user_due_date=None, purchase_date=date(2037, 1, 2))

    assert any("vencimento" in e for e in ExpenseFormViewModel().validate(draft))


def test_preview_starts_at_the_current_installment(refs: dict[str, int]) -> None:
    preview = ExpenseFormViewModel().build_preview(_draft(refs), None)

    assert preview.valid
    assert len(preview.lines) == 10
    assert preview.lines[2].due_date == FIRST_DUE
    assert preview.lines[3].due_date == date(2037, 2, 11)
    assert [line.is_existing for line in preview.lines[:3]] == [True, True, False]


def _save(session_factory: SessionFactory, draft: ExpenseDraft) -> int:
    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors
    assert result.expense_id is not None
    return result.expense_id


def test_save_stores_creditor_and_leaves_open_installments_unpaid(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    expense_id = _save(session_factory, _draft(refs, total_amount=300_000))

    with unit_of_work(session_factory) as session:
        expense = ExpenseRepository(session).get(expense_id)
        installments = InstallmentRepository(session).list_by_expense(expense_id)
        paid = {
            i.number: PaymentRepository(session).total_paid_for_installment(i.id)
            for i in installments
        }
    assert expense is not None and expense.creditor_id == refs["creditor"]
    assert len(installments) == 10
    assert {i.amount for i in installments} == {30_000}
    assert [n for n, total in paid.items() if total > 0] == [1, 2]
    assert next(i for i in installments if i.number == 3).due_date == FIRST_DUE


def test_save_rejects_a_creditor_who_cannot_receive(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    result = ExpenseFormViewModel(session_factory).save(
        _draft(refs, creditor_id=refs["other_owner"])
    )

    assert not result.ok
    assert any("Credor" in e for e in result.errors)


def test_save_rejects_an_inactive_creditor(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    from db.repositories import PersonRepository

    with unit_of_work(session_factory) as session:
        PersonRepository(session).set_active(refs["creditor"], False)

    result = ExpenseFormViewModel(session_factory).save(_draft(refs))

    assert not result.ok and any("Credor" in e for e in result.errors)


def test_save_rejects_the_owner_as_creditor(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    from dataclasses import replace as _replace

    from db.repositories import PersonRepository

    with unit_of_work(session_factory) as session:
        repo = PersonRepository(session)
        owner = repo.get_person(refs["owner"])
        repo.update_person(_replace(owner, can_be_creditor=True))

    result = ExpenseFormViewModel(session_factory).save(_draft(refs, creditor_id=refs["owner"]))

    assert not result.ok
    assert any("dono" in e.lower() and "credor" in e.lower() for e in result.errors)


def test_creditor_is_ignored_for_other_payment_methods(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    draft = _draft(
        refs, payment_method_id=refs["pix"], payment_method_type="pix",
        total_installments=1, current_installment=1, total_amount=5_000,
        purchase_date=date(2037, 1, 2),
    )

    expense_id = _save(session_factory, draft)

    with unit_of_work(session_factory) as session:
        assert ExpenseRepository(session).get(expense_id).creditor_id is None  # type: ignore[union-attr]
