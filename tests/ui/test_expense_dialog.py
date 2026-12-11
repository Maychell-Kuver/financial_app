"""Headless Qt tests for ui.windows.expense_dialog.ExpenseDialog.

ExpenseDialog is the thin form over ExpenseFormViewModel: reference combos
built from ReferenceDataViewModel, dynamic modality/debtor fields driven by
``compute_visibility``, a live installment preview from ``build_preview`` and a
save that delegates to ``ExpenseFormViewModel.save``. These tests exercise the
*wiring* — selecting a card reveals the modality field, a requires_debtor
category reveals the debtor field, a valid OK persists exactly one expense and
an invalid OK surfaces errors and persists nothing — not pixels.

Covers Requirement 4.1-4.4 (dynamic fields), 5.1 (live preview), 9.3/9.4
(dialog save + refresh) and 10.4 (errors shown, no crash, nothing persisted).
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Card

from db.repositories import (
    CardRepository,
    CategoryRepository,
    ExpenseRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.unit_of_work import unit_of_work
from ui.windows.expense_dialog import ExpenseDialog


def _seed_references(session_factory: sessionmaker[Session]) -> dict[str, int]:
    """Seed people, categories, payment methods and a card; return their ids."""
    with unit_of_work(session_factory) as session:
        person_id = PersonRepository(session).add(name="Alice")
        debtor_id = PersonRepository(session).add(name="Bob")
        plain_category = CategoryRepository(session).add(
            name="Mercado", requires_debtor=False
        )
        debtor_category = CategoryRepository(session).add(
            name="Empréstimo", requires_debtor=True
        )
        pix_id = PaymentMethodRepository(session).add(name="Pix", type="pix")
        card_method_id = PaymentMethodRepository(session).add(
            name="Nubank", type="card"
        )
        CardRepository(session).add(
            Card(
                payment_method_id=card_method_id,
                nickname="Roxinho",
                bank="Nubank",
                closing_day=1,
                due_day=10,
            )
        )
    return {
        "person_id": person_id,
        "debtor_id": debtor_id,
        "plain_category": plain_category,
        "debtor_category": debtor_category,
        "pix_id": pix_id,
        "card_method_id": card_method_id,
    }


def _select_combo_by_data(combo: object, value: int) -> None:
    """Select the combo entry whose userData equals ``value``."""
    index = combo.findData(value)
    assert index >= 0, f"no combo entry for {value}"
    combo.setCurrentIndex(index)


def test_selecting_card_payment_method_reveals_modality(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Choosing a card payment method shows the modality field."""
    ids = _seed_references(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)

    _select_combo_by_data(dialog.payment_method_combo, ids["pix_id"])
    assert not dialog.modality_combo.isVisibleTo(dialog)

    _select_combo_by_data(dialog.payment_method_combo, ids["card_method_id"])
    assert dialog.modality_combo.isVisibleTo(dialog)


def test_selecting_requires_debtor_category_reveals_debtor(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Choosing a requires_debtor category shows the debtor field."""
    ids = _seed_references(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)

    _select_combo_by_data(dialog.category_combo, ids["plain_category"])
    assert not dialog.debtor_combo.isVisibleTo(dialog)

    _select_combo_by_data(dialog.category_combo, ids["debtor_category"])
    assert dialog.debtor_combo.isVisibleTo(dialog)


def test_valid_ok_persists_one_expense(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """A valid OK saves exactly one expense readable in a fresh session."""
    ids = _seed_references(session_factory)
    today = date.today()
    dialog = ExpenseDialog(session_factory=session_factory)

    dialog.name_edit.setText("Compra teste")
    dialog.amount_edit.setText("100,00")
    dialog.installments_spin.setValue(1)
    _select_combo_by_data(dialog.person_combo, ids["person_id"])
    _select_combo_by_data(dialog.category_combo, ids["plain_category"])
    _select_combo_by_data(dialog.payment_method_combo, ids["pix_id"])
    dialog.purchase_date_edit.setText("15/" f"{today.month:02d}/{today.year}")

    dialog.on_accept()

    with unit_of_work(session_factory) as session:
        saved = ExpenseRepository(session).list_by_period(today.year, today.month)
    assert len(saved) == 1
    assert saved[0].name == "Compra teste"
    assert saved[0].total_amount == 10_000


def test_invalid_ok_surfaces_errors_and_persists_nothing(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """An invalid OK shows an error and writes no expense."""
    ids = _seed_references(session_factory)
    today = date.today()
    dialog = ExpenseDialog(session_factory=session_factory)

    # Empty name → validation fails before touching the database.
    dialog.name_edit.setText("")
    dialog.amount_edit.setText("100,00")
    dialog.installments_spin.setValue(1)
    _select_combo_by_data(dialog.person_combo, ids["person_id"])
    _select_combo_by_data(dialog.category_combo, ids["plain_category"])
    _select_combo_by_data(dialog.payment_method_combo, ids["pix_id"])
    dialog.purchase_date_edit.setText(f"15/{today.month:02d}/{today.year}")

    dialog.on_accept()

    assert dialog.error_label.text() != ""
    with unit_of_work(session_factory) as session:
        saved = ExpenseRepository(session).list_by_period(today.year, today.month)
    assert saved == []


def test_live_preview_updates_on_amount_change(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Entering an amount updates the live installment preview label."""
    ids = _seed_references(session_factory)
    today = date.today()
    dialog = ExpenseDialog(session_factory=session_factory)

    _select_combo_by_data(dialog.payment_method_combo, ids["pix_id"])
    dialog.purchase_date_edit.setText(f"15/{today.month:02d}/{today.year}")
    dialog.amount_edit.setText("120,00")
    dialog.installments_spin.setValue(3)
    dialog.refresh_preview()

    assert "3x" in dialog.preview_label.text()


def _pix_dialog(session_factory: sessionmaker[Session]) -> ExpenseDialog:
    """Build a dialog on the Pix method with a purchase date in the current month."""
    ids = _seed_references(session_factory)
    today = date.today()
    dialog = ExpenseDialog(session_factory=session_factory)
    _select_combo_by_data(dialog.payment_method_combo, ids["pix_id"])
    # Combos are alphabetical, so the first category is no longer the plain one.
    _select_combo_by_data(dialog.category_combo, ids["plain_category"])
    dialog.purchase_date_edit.setText(f"15/{today.month:02d}/{today.year}")
    return dialog


def test_value_type_combo_visible_only_with_multiple_installments(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """The value-type selector shows for M > 1 and hides for M == 1 (Req 1.1, 1.2)."""
    dialog = _pix_dialog(session_factory)

    dialog.installments_spin.setValue(1)
    assert not dialog.value_type_combo.isVisibleTo(dialog)
    assert not dialog.value_type_label.isVisibleTo(dialog)

    dialog.installments_spin.setValue(2)
    assert dialog.value_type_combo.isVisibleTo(dialog)
    assert dialog.value_type_label.isVisibleTo(dialog)


def test_value_type_combo_defaults_to_installment_value(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """The default entry is 'Valor da parcela' at index 0 (Req 1.3)."""
    dialog = _pix_dialog(session_factory)

    assert dialog.value_type_combo.currentIndex() == 0
    assert dialog.value_type_combo.currentData() == "installment"
    assert dialog.value_type_combo.currentText() == "Valor da parcela"


def test_current_installment_spin_default_and_visibility(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """The current-installment spin is always visible and starts at 1 (Req 2.1)."""
    dialog = _pix_dialog(session_factory)

    assert dialog.current_installment_spin.value() == 1
    assert dialog.current_installment_spin.isVisibleTo(dialog)
    dialog.installments_spin.setValue(6)
    assert dialog.current_installment_spin.isVisibleTo(dialog)


def test_current_installment_max_follows_installments_and_clamps(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Spin max tracks M and the value drops when the max falls below it."""
    dialog = _pix_dialog(session_factory)

    dialog.installments_spin.setValue(12)
    assert dialog.current_installment_spin.maximum() == 12
    dialog.current_installment_spin.setValue(10)

    dialog.installments_spin.setValue(4)
    assert dialog.current_installment_spin.maximum() == 4
    assert dialog.current_installment_spin.value() == 4


def test_preview_label_is_multiline_with_paid_markers(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Long plans are compacted: paid summary, 6 pending, '...' and the last line.

    Contract change: a 12x plan is no longer printed in full (one row per
    installment); the paid ones collapse into a single '✓ N parcelas pagas' row.
    """
    dialog = _pix_dialog(session_factory)

    dialog.amount_edit.setText("100,00")
    dialog.installments_spin.setValue(12)
    dialog.current_installment_spin.setValue(5)

    lines = dialog.preview_label.text().split("\n")
    assert len(lines) == 10
    assert lines[1] == "✓ 4 parcelas pagas"
    assert lines[2].startswith("5/12") and "✓" not in lines[2]
    assert lines[7].startswith("10/12")
    assert lines[8] == "..."
    assert lines[9].startswith("12/12") and "(paga)" not in lines[9]


def test_installment_mode_saves_full_total(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Installment mode with 100,00 x 12 persists total_amount == 120000 (Req 1.5)."""
    dialog = _pix_dialog(session_factory)
    today = date.today()

    dialog.name_edit.setText("Compra parcelada")
    dialog.amount_edit.setText("100,00")
    dialog.installments_spin.setValue(12)
    dialog.on_accept()

    with unit_of_work(session_factory) as session:
        saved = ExpenseRepository(session).list_by_period(today.year, today.month)
    assert len(saved) == 1
    assert saved[0].total_amount == 120_000
