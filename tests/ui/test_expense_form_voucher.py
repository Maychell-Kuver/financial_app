"""Expense form behaviour for the Vale payment method (voucher-card feature).

RED phase: ``voucher`` is not yet a known payment type in the expense form
rules. A Vale spends like debit: no modality selector, a single installment,
mandatory purchase date, due date equal to the purchase date.
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
)

from tests.ui.card_support import ensure_support_refs
from tests.ui.person_support import seed_person
from tests.ui.voucher_support import reset_voucher_tables, seed_voucher
from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel, compute_visibility
from ui.windows.expense_dialog import ExpenseDialog

PURCHASE = date(2026, 12, 10)


def _draft(
    *,
    purchase_date: date | None = PURCHASE,
    user_due_date: date | None = None,
    total_installments: int = 1,
    payment_method_id: int = 3,
    person_id: int = 1,
    category_id: int = 1,
) -> ExpenseDraft:
    return ExpenseDraft(
        name="Almoço",
        total_amount=3_000,
        ref_month=PURCHASE.month,
        ref_year=PURCHASE.year,
        person_id=person_id,
        category_id=category_id,
        payment_method_id=payment_method_id,
        payment_method_type="voucher",
        total_installments=total_installments,
        purchase_date=purchase_date,
        user_due_date=user_due_date,
        modality=None,
        debtor_id=None,
        split=False,
        split_debtor_ids=[],
        card=None,
    )


# ------------------------------------------------------- pure view-model


def test_voucher_hides_the_modality_selector() -> None:
    assert compute_visibility("voucher", False).show_modality is False


def test_preview_is_one_line_due_on_the_purchase_date() -> None:
    preview = ExpenseFormViewModel().build_preview(_draft(), None)

    assert preview.valid
    assert [(line.number, line.due_date) for line in preview.lines] == [(1, PURCHASE)]
    assert [(l.reference_month, l.reference_year) for l in preview.lines] == [(12, 2026)]


def test_valid_voucher_draft_has_no_errors() -> None:
    assert ExpenseFormViewModel().validate(_draft()) == []


def test_missing_purchase_date_is_an_error_even_with_a_user_due_date() -> None:
    errors = ExpenseFormViewModel().validate(
        _draft(purchase_date=None, user_due_date=date(2026, 12, 20))
    )

    assert len(errors) == 1
    assert "compra" in errors[0].lower() and "vale" in errors[0].lower()


@pytest.mark.parametrize("installments", [2, 12])
def test_more_than_one_installment_is_an_error_naming_the_value(installments: int) -> None:
    errors = ExpenseFormViewModel().validate(_draft(total_installments=installments))

    assert len(errors) == 1
    assert str(installments) in errors[0] and "parcela" in errors[0].lower()


def test_other_payment_types_keep_their_date_rules() -> None:
    """Regression guard: pix still accepts a user due date without purchase date."""
    draft = _draft(purchase_date=None, user_due_date=date(2026, 12, 20))
    draft.payment_method_type = "pix"

    assert ExpenseFormViewModel().validate(draft) == []


# ------------------------------------------------------------- persistence


@pytest.fixture
def seeded(session_factory: sessionmaker[Session]) -> dict[str, int]:
    reset_voucher_tables(session_factory)
    owner = seed_person(session_factory, "Sueli")
    voucher = seed_voucher(session_factory, "Alelo", owner)
    person_id, category_id = ensure_support_refs(session_factory)
    with unit_of_work(session_factory) as session:
        pix_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
    return {
        "method_id": voucher.payment_method_id,
        "pix_id": pix_id,
        "person_id": person_id,
        "category_id": category_id,
    }


def test_save_persists_one_expense_without_modality_and_one_installment(
    session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    draft = _draft(
        payment_method_id=seeded["method_id"],
        person_id=seeded["person_id"],
        category_id=seeded["category_id"],
    )

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok is True and result.expense_id is not None
    with unit_of_work(session_factory) as session:
        expense = ExpenseRepository(session).list_by_period(2026, 12)[0]
        installments = InstallmentRepository(session).list_by_expense(result.expense_id)
    assert (expense.modality, expense.total_installments) == (None, 1)
    assert expense.payment_method_id == seeded["method_id"]
    assert [(i.number, i.amount, i.due_date) for i in installments] == [(1, 3_000, PURCHASE)]


def test_save_without_purchase_date_writes_nothing(
    session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    draft = _draft(
        purchase_date=None,
        user_due_date=date(2026, 12, 20),
        payment_method_id=seeded["method_id"],
        person_id=seeded["person_id"],
        category_id=seeded["category_id"],
    )

    result = ExpenseFormViewModel(session_factory).save(draft)

    assert result.ok is False
    with unit_of_work(session_factory) as session:
        assert ExpenseRepository(session).list_by_period(2026, 12) == []


# ------------------------------------------------------------------ dialog


def _select(combo: object, value: int) -> None:
    index = combo.findData(value)
    assert index >= 0, f"no combo entry for {value}"
    combo.setCurrentIndex(index)


def test_dialog_lists_the_voucher_and_hides_modality_when_selected(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)

    _select(dialog.payment_method_combo, seeded["method_id"])

    assert not dialog.modality_combo.isVisibleTo(dialog)


def test_dialog_locks_installments_to_one_for_a_voucher_and_unlocks_after(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)
    _select(dialog.payment_method_combo, seeded["pix_id"])
    dialog.installments_spin.setValue(5)

    _select(dialog.payment_method_combo, seeded["method_id"])

    assert dialog.installments_spin.value() == 1
    assert dialog.installments_spin.maximum() == 1
    assert dialog.installments_spin.isEnabled() is False

    _select(dialog.payment_method_combo, seeded["pix_id"])

    assert dialog.installments_spin.isEnabled() is True
    assert dialog.installments_spin.maximum() > 1


def test_dialog_saves_a_voucher_expense_due_on_the_purchase_date(
    qt_app: object, session_factory: sessionmaker[Session], seeded: dict[str, int]
) -> None:
    dialog = ExpenseDialog(session_factory=session_factory)
    dialog.name_edit.setText("Almoço")
    dialog.amount_edit.setText("30,00")
    _select(dialog.payment_method_combo, seeded["method_id"])
    dialog.purchase_date_edit.setText("10/12/2026")

    dialog.on_accept()

    with unit_of_work(session_factory) as session:
        saved = ExpenseRepository(session).list_by_period(2026, 12)
        due = InstallmentRepository(session).list_by_expense(saved[0].id)[0].due_date
    assert len(saved) == 1 and due == PURCHASE
