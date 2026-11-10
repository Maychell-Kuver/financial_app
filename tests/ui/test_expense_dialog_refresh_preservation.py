"""Preservation for defect A: signals that already refresh the preview.

Observed on unfixed code: amount, installments, current installment, value
type, modality and payment method changes rebuild ``preview_label`` on their
own, and save recomputes the schedule from the current fields regardless of
the preview state. Adding the date signals must not break any of this
(Property 2, Requirement 3.9). These tests PASS on unfixed code.
"""

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Card

from db.repositories import (
    CardRepository,
    CategoryRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.unit_of_work import unit_of_work
from ui.windows.expense_dialog import ExpenseDialog


def _seed(session_factory: sessionmaker[Session]) -> dict[str, int]:
    """Seed a person, a category, a Pix method and a Nubank card (3 / 11)."""
    with unit_of_work(session_factory) as session:
        person_id = PersonRepository(session).add(name="Alice")
        category_id = CategoryRepository(session).add(
            name="Mercado", requires_debtor=False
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
                closing_day=3,
                due_day=11,
            )
        )
    return {
        "person_id": person_id,
        "category_id": category_id,
        "pix_id": pix_id,
        "card_method_id": card_method_id,
    }


def _select(combo: object, value: object) -> None:
    """Select the combo entry whose userData equals ``value``."""
    index = combo.findData(value)
    assert index >= 0, f"no combo entry for {value}"
    combo.setCurrentIndex(index)


def _pix_dialog(
    session_factory: sessionmaker[Session],
) -> tuple[ExpenseDialog, dict[str, int]]:
    """Dialog on Pix with a fixed purchase date and an amount."""
    ids = _seed(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)
    _select(dialog.person_combo, ids["person_id"])
    _select(dialog.category_combo, ids["category_id"])
    _select(dialog.payment_method_combo, ids["pix_id"])
    dialog.purchase_date_edit.setText("10/11/2026")
    dialog.amount_edit.setText("100,00")
    dialog.refresh_preview()
    return dialog, ids


def _assert_signal_refreshed(dialog: ExpenseDialog, before: str) -> None:
    """The label changed on its own and matches a manual refresh."""
    after = dialog.preview_label.text()
    assert after != before
    dialog.refresh_preview()
    assert dialog.preview_label.text() == after


def test_amount_change_refreshes_preview(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    dialog, _ = _pix_dialog(session_factory)
    before = dialog.preview_label.text()
    assert "100,00" in before

    dialog.amount_edit.setText("250,00")

    assert "250,00" in dialog.preview_label.text()
    _assert_signal_refreshed(dialog, before)


def test_installments_change_refreshes_preview(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    dialog, _ = _pix_dialog(session_factory)
    before = dialog.preview_label.text()

    dialog.installments_spin.setValue(3)

    assert "3/3" in dialog.preview_label.text()
    _assert_signal_refreshed(dialog, before)


def test_current_installment_change_refreshes_preview(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    dialog, _ = _pix_dialog(session_factory)
    dialog.installments_spin.setValue(3)
    before = dialog.preview_label.text()

    dialog.current_installment_spin.setValue(2)

    _assert_signal_refreshed(dialog, before)


def test_value_type_change_refreshes_preview(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    dialog, _ = _pix_dialog(session_factory)
    dialog.installments_spin.setValue(4)
    before = dialog.preview_label.text()

    _select(dialog.value_type_combo, "total")

    _assert_signal_refreshed(dialog, before)


def test_modality_change_refreshes_preview(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Credit (due 11/12) to debit (due = purchase date) changes the preview."""
    dialog, ids = _pix_dialog(session_factory)
    _select(dialog.payment_method_combo, ids["card_method_id"])
    _select(dialog.modality_combo, "credit")
    dialog.refresh_preview()
    before = dialog.preview_label.text()

    _select(dialog.modality_combo, "debit")

    _assert_signal_refreshed(dialog, before)


def test_payment_method_change_refreshes_preview(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    dialog, ids = _pix_dialog(session_factory)
    _select(dialog.payment_method_combo, ids["card_method_id"])
    _select(dialog.modality_combo, "credit")
    dialog.refresh_preview()
    before = dialog.preview_label.text()

    _select(dialog.payment_method_combo, ids["pix_id"])

    _assert_signal_refreshed(dialog, before)


def test_save_recomputes_schedule_from_current_fields(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """A stale preview (no date) does not affect what save persists."""
    ids = _seed(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)
    _select(dialog.person_combo, ids["person_id"])
    _select(dialog.category_combo, ids["category_id"])
    _select(dialog.payment_method_combo, ids["card_method_id"])
    _select(dialog.modality_combo, "credit")
    dialog.name_edit.setText("Compra")
    dialog.amount_edit.setText("100,00")
    # Deterministic stale state (independent of date.today()): purchase date
    # before closing (02/11) previews 11/11/2026; signals blocked so the label
    # is only built by the explicit refresh below.
    dialog.purchase_date_edit.blockSignals(True)
    dialog.purchase_date_edit.setText("02/11/2026")
    dialog.purchase_date_edit.blockSignals(False)
    dialog.refresh_preview()
    stale = dialog.preview_label.text()
    assert "11/12/2026" not in stale

    dialog.purchase_date_edit.setText("10/11/2026")
    dialog.on_accept()

    assert dialog.error_label.text() == ""
    with unit_of_work(session_factory) as session:
        rows = InstallmentRepository(session).list_by_due_period(2026, 12)
        assert [row.due_date.isoformat() for row in rows] == ["2026-12-11"]
