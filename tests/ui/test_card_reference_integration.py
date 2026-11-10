from ui.viewmodels.card_management import CardManagementViewModel

"""Card management → real ExpenseDialog integration (headless Qt, real SQLite).

A card created, edited or deleted through ``CardManagementViewModel`` must show
up (or disappear) in the real ``ExpenseDialog`` opened afterwards, with no code
change in the dialog: the reference combos are read from the database on every
open. Covers Requirements 8.1-8.8 and 10.4-10.6.
"""

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import PaymentMethodRepository

from ui.dto import CardFormValues
from ui.unit_of_work import unit_of_work
from ui.windows.expense_dialog import ExpenseDialog


def _create_card(
    session_factory: sessionmaker[Session], nickname: str = "Roxinho", due_day: str = "10"
) -> int:
    """Create a card through the viewmodel and return its card id."""
    result = CardManagementViewModel(session_factory).create(
        CardFormValues(nickname, "Nubank", "3", due_day)
    )
    assert result.ok, result.messages
    assert result.card_id is not None
    return result.card_id


def _seed_non_card_methods(session_factory: sessionmaker[Session]) -> None:
    """Seed Pix and Dinheiro, the payment methods that are not cards."""
    with unit_of_work(session_factory) as session:
        PaymentMethodRepository(session).add(name="Pix", type="pix")
        PaymentMethodRepository(session).add(name="Dinheiro", type="cash")


def _combo_texts(dialog: ExpenseDialog) -> list[str]:
    """Return every visible label of the 'Forma de pagamento' combo."""
    combo = dialog.payment_method_combo
    return [combo.itemText(index) for index in range(combo.count())]


def _select_by_text(dialog: ExpenseDialog, text: str) -> None:
    """Select the payment-method combo entry with the given label."""
    index = dialog.payment_method_combo.findText(text)
    assert index >= 0, f"no payment method option {text!r}"
    dialog.payment_method_combo.setCurrentIndex(index)


def _select_modality(dialog: ExpenseDialog, code: str) -> None:
    """Select 'credit' or 'debit' in the modality combo."""
    index = dialog.modality_combo.findData(code)
    assert index >= 0, f"no modality {code!r}"
    dialog.modality_combo.setCurrentIndex(index)


def _fill_preview_inputs(dialog: ExpenseDialog) -> None:
    """Fill amount/date so the preview has one line, purchased on the 15th."""
    today = date.today()
    dialog.purchase_date_edit.setText(f"15/{today.month:02d}/{today.year}")
    dialog.amount_edit.setText("100,00")
    dialog.installments_spin.setValue(1)


def _first_line_date(dialog: ExpenseDialog) -> str:
    """Return the due date text (DD/MM/YYYY) of the first preview line."""
    lines = dialog.preview_label.text().split("\n")
    assert len(lines) >= 2, f"preview has no installment line: {lines!r}"
    return lines[1].split(" — ")[-1]


def _credit_dialog(session_factory: sessionmaker[Session], due_day: str) -> ExpenseDialog:
    """Create a card, open the dialog and select it with credit modality."""
    _create_card(session_factory, "Roxinho", due_day)
    dialog = ExpenseDialog(session_factory=session_factory)
    _select_by_text(dialog, "Roxinho")
    _select_modality(dialog, "credit")
    _fill_preview_inputs(dialog)
    return dialog


def test_created_card_appears_exactly_once_in_payment_combo(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """A created card is listed once in 'Forma de pagamento' (Req 8.1, 10.4)."""
    _seed_non_card_methods(session_factory)
    _create_card(session_factory, "Roxinho")

    dialog = ExpenseDialog(session_factory=session_factory)

    assert _combo_texts(dialog).count("Roxinho") == 1


def test_selecting_card_reveals_modality_and_other_method_hides_it(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Card shows the credit/debit selector; a non-card method hides it (Req 8.2, 10.5)."""
    _seed_non_card_methods(session_factory)
    _create_card(session_factory, "Roxinho")
    dialog = ExpenseDialog(session_factory=session_factory)

    _select_by_text(dialog, "Pix")
    assert not dialog.modality_combo.isVisibleTo(dialog)

    _select_by_text(dialog, "Roxinho")
    assert dialog.modality_combo.isVisibleTo(dialog)

    _select_by_text(dialog, "Dinheiro")
    assert not dialog.modality_combo.isVisibleTo(dialog)


def test_credit_preview_uses_card_due_day(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """With credit selected the first due date falls on the card's due_day (Req 8.3, 10.6)."""
    dialog = _credit_dialog(session_factory, due_day="20")

    assert _first_line_date(dialog).startswith("20/")


def test_edited_due_day_is_reflected_in_credit_preview(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """After editing due_day, a new dialog previews with the new day (Req 8.3, 8.7)."""
    card_id = _create_card(session_factory, "Roxinho", "20")
    result = CardManagementViewModel(session_factory).update(
        card_id, CardFormValues("Roxinho", "Nubank", "3", "25")
    )
    assert result.ok, result.messages
    dialog = ExpenseDialog(session_factory=session_factory)
    _select_by_text(dialog, "Roxinho")
    _select_modality(dialog, "credit")
    _fill_preview_inputs(dialog)

    assert _first_line_date(dialog).startswith("25/")


def test_debit_hides_the_credit_preview(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Switching to debit drops the due_day-based credit preview (Req 8.4, 10.6)."""
    dialog = _credit_dialog(session_factory, due_day="20")
    assert _first_line_date(dialog).startswith("20/")

    _select_modality(dialog, "debit")

    text = dialog.preview_label.text()
    assert "20/" not in text


def test_edited_nickname_shows_new_and_omits_old(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Renaming a card lists the new nickname and drops the old one (Req 8.5)."""
    card_id = _create_card(session_factory, "Roxinho")
    result = CardManagementViewModel(session_factory).update(
        card_id, CardFormValues("Azulzinho", "Nubank", "3", "10")
    )
    assert result.ok, result.messages

    texts = _combo_texts(ExpenseDialog(session_factory=session_factory))

    assert texts.count("Azulzinho") == 1
    assert "Roxinho" not in texts


def test_deleted_card_is_removed_from_payment_combo(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """A deleted card no longer appears in the combo (Req 8.6)."""
    _seed_non_card_methods(session_factory)
    card_id = _create_card(session_factory, "Roxinho")
    result = CardManagementViewModel(session_factory).delete(card_id)
    assert result.ok, result.messages

    texts = _combo_texts(ExpenseDialog(session_factory=session_factory))

    assert "Roxinho" not in texts
    assert "Pix" in texts


def test_without_cards_combo_lists_only_non_card_methods(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """No cards: only non-card methods, modality hidden, no error (Req 8.8)."""
    _seed_non_card_methods(session_factory)

    dialog = ExpenseDialog(session_factory=session_factory)

    assert sorted(_combo_texts(dialog)) == ["Dinheiro", "Pix"]
    assert not dialog.modality_combo.isVisibleTo(dialog)
    assert dialog.error_label.text() == ""
