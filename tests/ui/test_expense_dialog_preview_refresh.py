"""Bug condition exploration for defect A: the preview ignores date edits.

``ExpenseDialog._connect_signals`` wires amount, installments, current
installment, value type, modality and payment method to ``refresh_preview`` but
not ``purchase_date_edit.textChanged`` nor ``due_date_edit.textChanged``. A
preview computed while a date field was empty therefore stays stale after the
user types the date, even though save recomputes from the current fields.

These tests MUST FAIL on unfixed code (Property 5, Requirements 1.6, 2.8).
"""

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Card

from db.repositories import (
    CardRepository,
    CategoryRepository,
    PaymentMethodRepository,
    PersonRepository,
)

from ui.unit_of_work import unit_of_work
from ui.windows.expense_dialog import ExpenseDialog


def _seed(session_factory: sessionmaker[Session]) -> dict[str, int]:
    """Seed a person, a category, a boleto method and a Nubank card (3 / 11)."""
    with unit_of_work(session_factory) as session:
        person_id = PersonRepository(session).add(name="Alice")
        category_id = CategoryRepository(session).add(
            name="Mercado", requires_debtor=False
        )
        boleto_id = PaymentMethodRepository(session).add(name="Boleto", type="boleto")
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
        "boleto_id": boleto_id,
        "card_method_id": card_method_id,
    }


def _select(combo: object, value: int) -> None:
    """Select the combo entry whose userData equals ``value``."""
    index = combo.findData(value)
    assert index >= 0, f"no combo entry for {value}"
    combo.setCurrentIndex(index)


def _credit_dialog(session_factory: sessionmaker[Session]) -> ExpenseDialog:
    """Dialog on the Nubank credit card with an amount and NO purchase date."""
    ids = _seed(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)
    _select(dialog.person_combo, ids["person_id"])
    _select(dialog.category_combo, ids["category_id"])
    _select(dialog.payment_method_combo, ids["card_method_id"])
    dialog.amount_edit.setText("100,00")
    dialog.refresh_preview()
    return dialog


def test_typing_purchase_date_refreshes_credit_preview(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Typing 10/11/2026 (closing 3, due 11) must show the 11/12/2026 due date."""
    dialog = _credit_dialog(session_factory)
    # Deterministic stale state (independent of date.today()): a purchase date
    # before closing (02/11) previews 11/11/2026; signals are blocked so only
    # the explicit refresh builds this preview, as if computed before typing.
    dialog.purchase_date_edit.blockSignals(True)
    dialog.purchase_date_edit.setText("02/11/2026")
    dialog.purchase_date_edit.blockSignals(False)
    dialog.refresh_preview()
    assert "11/12/2026" not in dialog.preview_label.text()

    dialog.purchase_date_edit.setText("10/11/2026")

    assert "11/12/2026" in dialog.preview_label.text()


def test_typing_due_date_refreshes_boleto_preview(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """For a boleto the user due date drives the preview and must refresh it."""
    ids = _seed(session_factory)
    dialog = ExpenseDialog(session_factory=session_factory)
    _select(dialog.payment_method_combo, ids["boleto_id"])
    dialog.amount_edit.setText("100,00")
    dialog.refresh_preview()
    assert "15/03/2027" not in dialog.preview_label.text()

    dialog.due_date_edit.setText("15/03/2027")

    assert "15/03/2027" in dialog.preview_label.text()


def test_partial_date_while_typing_does_not_raise_and_recovers(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Keystroke-by-keystroke typing never raises; the full date yields a preview."""
    dialog = _credit_dialog(session_factory)

    for typed in ("1", "10", "10/", "10/1", "10/11", "10/11/2026"):
        dialog.purchase_date_edit.setText(typed)
        assert isinstance(dialog.preview_label.text(), str)

    assert "11/12/2026" in dialog.preview_label.text()
