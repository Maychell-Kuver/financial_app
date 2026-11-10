from ui.windows.cards_dialog import CardsDialog

"""View tests for CardsDialog (offscreen Qt) against a real migrated SQLite.

RED phase of card-management task 5.2: ``ui.windows.cards_dialog`` does not
exist yet, so collection fails with ImportError. Modal dialogs (confirmation
and card form) are driven with ``QTimer.singleShot(0, ...)`` acting on
``QApplication.activeModalWidget()``; no fakes (Req 1.1, 1.2, 1.4, 1.5, 5.1,
5.2, 5.4, 5.8, 9.1, 9.3).
"""

import os
from collections.abc import Callable

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.card_support import (
    reset_card_tables,
    seed_card,
    seed_expense_for,
    take_snapshot,
)
from ui.unit_of_work import unit_of_work

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SessionFactory = sessionmaker[Session]

LOAD_ERROR_TEXT = "Não foi possível carregar os cartões."
MIN_FONT_POINT_SIZE = 12


def _click_button(modal: QWidget, text: str) -> None:
    """Click the push button of ``modal`` whose label equals ``text``."""
    buttons = [b for b in modal.findChildren(QPushButton) if b.text() == text]
    assert buttons, f"no button {text!r} in {type(modal).__name__}"
    buttons[0].click()


def _answer_confirmation(label: str, seen: list[str]) -> None:
    """Schedule a click on ``label`` of the confirmation box; record its text."""

    def act() -> None:
        modal = QApplication.activeModalWidget()
        assert isinstance(modal, QMessageBox)
        seen.append(modal.text())
        seen.append("|".join(b.text() for b in modal.findChildren(QPushButton)))
        _click_button(modal, label)

    QTimer.singleShot(0, act)


def _fill_form(values: dict[str, str]) -> Callable[[], None]:
    """Return a callback that fills the active card form and clicks OK."""

    def act() -> None:
        modal = QApplication.activeModalWidget()
        assert isinstance(modal, QDialog)
        for attr, value in values.items():
            edit = getattr(modal, attr)
            assert isinstance(edit, QLineEdit)
            edit.setText(value)
        _click_button(modal, "OK")

    return act


def _nicknames(dialog: CardsDialog) -> list[str]:
    return [dialog.table.item(r, 0).text() for r in range(dialog.table.rowCount())]


def _new_dialog(qt_app: object, session_factory: SessionFactory) -> CardsDialog:
    reset_card_tables(session_factory)
    return CardsDialog(session_factory)


def test_rows_are_listed_per_card_sorted_by_nickname(
    qt_app: object, session_factory: SessionFactory
) -> None:
    reset_card_tables(session_factory)
    seed_card(session_factory, "Zeta", "Banco Z", 5, 15)
    seed_card(session_factory, "alfa", "Banco A", 1, 31)
    seed_card(session_factory, "Beta", "Banco B", 2, 20)

    dialog = CardsDialog(session_factory)

    assert _nicknames(dialog) == ["alfa", "Beta", "Zeta"]
    row = [dialog.table.item(0, c).text() for c in range(4)]
    assert row == ["alfa", "Banco A", "1", "31"]


def test_no_cards_gives_zero_rows_and_new_button_enabled(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _new_dialog(qt_app, session_factory)

    assert dialog.table.rowCount() == 0
    assert dialog.new_button.isEnabled()


def test_reloads_after_create_without_reopening(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _new_dialog(qt_app, session_factory)
    QTimer.singleShot(
        0,
        _fill_form(
            {
                "nickname_edit": "Nubank",
                "bank_edit": "Nu",
                "closing_day_edit": "3",
                "due_day_edit": "10",
            }
        ),
    )

    dialog.new_button.click()

    assert _nicknames(dialog) == ["Nubank"]


def test_reloads_after_edit_without_reopening(
    qt_app: object, session_factory: SessionFactory
) -> None:
    reset_card_tables(session_factory)
    seed_card(session_factory, "Antigo")
    dialog = CardsDialog(session_factory)
    dialog.table.selectRow(0)
    QTimer.singleShot(0, _fill_form({"nickname_edit": "Novo apelido"}))

    dialog.edit_button.click()

    assert _nicknames(dialog) == ["Novo apelido"]


def test_reloads_after_delete_without_reopening(
    qt_app: object, session_factory: SessionFactory
) -> None:
    reset_card_tables(session_factory)
    seed_card(session_factory, "Apagar")
    seed_card(session_factory, "Manter")
    dialog = CardsDialog(session_factory)
    dialog.table.selectRow(0)
    _answer_confirmation("Confirmar", [])

    dialog.delete_button.click()

    assert _nicknames(dialog) == ["Manter"]


def test_edit_and_delete_disabled_without_selection(
    qt_app: object, session_factory: SessionFactory
) -> None:
    reset_card_tables(session_factory)
    seed_card(session_factory, "Um")
    dialog = CardsDialog(session_factory)

    assert dialog.selected_card() is None
    assert not dialog.edit_button.isEnabled()
    assert not dialog.delete_button.isEnabled()

    dialog.table.selectRow(0)

    assert dialog.selected_card() is not None
    assert dialog.edit_button.isEnabled()
    assert dialog.delete_button.isEnabled()


def test_buttons_disabled_and_selection_cleared_after_delete(
    qt_app: object, session_factory: SessionFactory
) -> None:
    reset_card_tables(session_factory)
    seed_card(session_factory, "Primeiro")
    seed_card(session_factory, "Segundo")
    dialog = CardsDialog(session_factory)
    dialog.table.selectRow(0)
    _answer_confirmation("Confirmar", [])

    dialog.delete_button.click()

    assert dialog.selected_card() is None
    assert not dialog.table.selectionModel().hasSelection()
    assert not dialog.edit_button.isEnabled()
    assert not dialog.delete_button.isEnabled()


def test_delete_confirmation_is_pt_br_and_names_the_card(
    qt_app: object, session_factory: SessionFactory
) -> None:
    reset_card_tables(session_factory)
    seed_card(session_factory, "Roxinho")
    dialog = CardsDialog(session_factory)
    dialog.table.selectRow(0)
    seen: list[str] = []
    _answer_confirmation("Cancelar", seen)

    dialog.delete_button.click()

    assert "Roxinho" in seen[0]
    assert set(seen[1].split("|")) == {"Confirmar", "Cancelar"}


def test_refusing_delete_keeps_card_payment_method_and_selection(
    qt_app: object, session_factory: SessionFactory
) -> None:
    reset_card_tables(session_factory)
    card = seed_card(session_factory, "Fica")
    seed_expense_for(session_factory, card.payment_method_id)
    before = take_snapshot(session_factory)
    dialog = CardsDialog(session_factory)
    dialog.table.selectRow(0)
    _answer_confirmation("Cancelar", [])

    dialog.delete_button.click()

    assert take_snapshot(session_factory) == before
    assert _nicknames(dialog) == ["Fica"]
    selected = dialog.selected_card()
    assert selected is not None and selected.nickname == "Fica"
    assert dialog.delete_button.isEnabled()


def test_read_failure_keeps_rows_shows_error_and_new_enabled(
    qt_app: object, session_factory: SessionFactory
) -> None:
    from sqlalchemy import text

    reset_card_tables(session_factory)
    seed_card(session_factory, "Visivel")
    dialog = CardsDialog(session_factory)
    with unit_of_work(session_factory) as session:
        session.execute(text("DROP TABLE card"))

    dialog.reload()

    assert _nicknames(dialog) == ["Visivel"]
    assert LOAD_ERROR_TEXT in dialog.status_label.text()
    assert dialog.new_button.isEnabled()


def test_texts_are_pt_br(qt_app: object, session_factory: SessionFactory) -> None:
    dialog = _new_dialog(qt_app, session_factory)

    assert dialog.new_button.text() == "Novo cartão"
    assert dialog.edit_button.text() == "Editar"
    assert dialog.delete_button.text() == "Excluir"
    assert dialog.close_button.text() == "Fechar"
    headers = [
        dialog.table.horizontalHeaderItem(c).text()
        for c in range(dialog.table.columnCount())
    ]
    assert headers == ["Apelido", "Banco", "Fechamento", "Vencimento"]


def test_fonts_are_at_least_12pt(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = _new_dialog(qt_app, session_factory)
    widgets: list[QWidget] = [
        dialog,
        dialog.table,
        dialog.new_button,
        dialog.edit_button,
        dialog.delete_button,
        dialog.close_button,
        dialog.status_label,
    ]

    for widget in widgets:
        assert widget.font().pointSize() >= MIN_FONT_POINT_SIZE, type(widget).__name__


@pytest.fixture(autouse=True)
def _flush_pending_timers(qt_app: object) -> None:
    """Drain stray zero-delay timers so a failed test cannot leak into the next."""
    QApplication.processEvents()
