from ui.windows.card_form_dialog import CardFormDialog

"""View tests for CardFormDialog (card-management task 5.1, RED phase).

The module under test does not exist yet, so collection fails with ImportError.
Runs headless (offscreen). Covers labels/order, invalid input keeping the dialog
open with every field preserved, persistence failure (SQLite trigger), success
and edit mode, 12pt minimum font and the absence of validation in the view
(Req 2.8, 3.2, 3.4, 4.1, 9.1-9.4, 9.6).
"""

import os
from collections.abc import Iterator

import pytest
from PySide6.QtWidgets import QDialog, QFormLayout, QLabel, QLineEdit, QWidget
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.card_support import reset_card_tables, seed_card, take_snapshot
from ui.dto import CardRow
from ui.unit_of_work import unit_of_work
from ui.viewmodels.card_management import CardManagementViewModel

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SessionFactory = sessionmaker[Session]
EXPECTED_LABELS = ["Apelido", "Banco", "Dia de fechamento", "Dia de vencimento"]
MIN_POINT_SIZE = 12


def _fill(
    dialog: CardFormDialog, nickname: str, bank: str, closing: str, due: str
) -> None:
    dialog.nickname_edit.setText(nickname)
    dialog.bank_edit.setText(bank)
    dialog.closing_day_edit.setText(closing)
    dialog.due_day_edit.setText(due)


def _values(dialog: CardFormDialog) -> tuple[str, str, str, str]:
    return (
        dialog.nickname_edit.text(),
        dialog.bank_edit.text(),
        dialog.closing_day_edit.text(),
        dialog.due_day_edit.text(),
    )


def _run_sql(session_factory: SessionFactory, statement: str) -> None:
    with unit_of_work(session_factory) as session:
        session.execute(text(statement))


@pytest.fixture
def vm(session_factory: SessionFactory) -> CardManagementViewModel:
    reset_card_tables(session_factory)
    return CardManagementViewModel(session_factory)


@pytest.fixture
def fail_on_card_insert(session_factory: SessionFactory) -> Iterator[None]:
    _run_sql(
        session_factory,
        "CREATE TRIGGER fail_card_form BEFORE INSERT ON card "
        "BEGIN SELECT RAISE(ABORT, 'induced failure'); END",
    )
    try:
        yield
    finally:
        _run_sql(session_factory, "DROP TRIGGER IF EXISTS fail_card_form")


def _row_of(session_factory: SessionFactory, nickname: str) -> CardRow:
    card = seed_card(session_factory, nickname, "Banco X", 5, 15)
    return CardRow(
        id=card.id,
        payment_method_id=card.payment_method_id,
        nickname=card.nickname,
        bank=card.bank,
        closing_day=card.closing_day,
        due_day=card.due_day,
    )


def test_form_labels_exact_and_in_order(
    qt_app: object, vm: CardManagementViewModel
) -> None:
    """QFormLayout rows read Apelido, Banco, Dia de fechamento, Dia de vencimento."""
    dialog = CardFormDialog(vm, None, None)
    layout = dialog.findChild(QFormLayout)
    assert layout is not None
    labels = []
    for row in range(layout.rowCount()):
        item = layout.itemAt(row, QFormLayout.ItemRole.LabelRole)
        labels.append(item.widget().text())
    assert labels == EXPECTED_LABELS


def test_form_fields_are_line_edits_with_error_label(
    qt_app: object, vm: CardManagementViewModel
) -> None:
    """The four inputs are QLineEdit and error_label starts empty."""
    dialog = CardFormDialog(vm, None, None)
    for edit in (
        dialog.nickname_edit,
        dialog.bank_edit,
        dialog.closing_day_edit,
        dialog.due_day_edit,
    ):
        assert isinstance(edit, QLineEdit)
    assert isinstance(dialog.error_label, QLabel)
    assert dialog.error_label.text() == ""


@pytest.mark.parametrize(
    "values",
    [
        ("", "Nu", "3", "10"),
        ("Nubank", "   ", "3", "10"),
        ("Nubank", "Nu", "0", "10"),
        ("Nubank", "Nu", "3", "32"),
        ("Nubank", "Nu", "abc", "10"),
        ("Nubank", "Nu", "3", "3.5"),
        ("N" * 51, "Nu", "3", "10"),
    ],
)
def test_invalid_values_keep_dialog_open_and_preserve_fields(
    qt_app: object,
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    values: tuple[str, str, str, str],
) -> None:
    """Invalid input: not accepted, every field kept, pt-BR message, DB intact."""
    before = take_snapshot(session_factory)
    dialog = CardFormDialog(vm, None, None)
    _fill(dialog, *values)
    dialog.on_accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert _values(dialog) == values
    assert dialog.error_label.text().strip() != ""
    assert take_snapshot(session_factory) == before


def test_error_label_message_is_portuguese(
    qt_app: object, vm: CardManagementViewModel
) -> None:
    """The message shown for an invalid day mentions the offending value."""
    dialog = CardFormDialog(vm, None, None)
    _fill(dialog, "Nubank", "Nu", "32", "10")
    dialog.on_accept()
    assert "32" in dialog.error_label.text()


def test_persistence_failure_preserves_values(
    qt_app: object,
    session_factory: SessionFactory,
    vm: CardManagementViewModel,
    fail_on_card_insert: None,
) -> None:
    """A trigger-induced failure keeps the dialog open with all values and a message."""
    before = take_snapshot(session_factory)
    dialog = CardFormDialog(vm, None, None)
    values = ("Nubank", "Nu Pagamentos", "3", "10")
    _fill(dialog, *values)
    dialog.on_accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert _values(dialog) == values
    assert dialog.error_label.text().strip() != ""
    assert take_snapshot(session_factory) == before


def test_duplicate_nickname_message_and_values_preserved(
    qt_app: object, session_factory: SessionFactory, vm: CardManagementViewModel
) -> None:
    """A case-insensitive duplicate stays open and shows the duplicate message."""
    seed_card(session_factory, "Nubank")
    dialog = CardFormDialog(vm, None, None)
    values = ("NUBANK", "Outro", "4", "11")
    _fill(dialog, *values)
    dialog.on_accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert _values(dialog) == values
    assert "Já existe uma forma de pagamento com o apelido 'NUBANK'." in (
        dialog.error_label.text()
    )


def test_valid_create_accepts_and_persists(
    qt_app: object, session_factory: SessionFactory, vm: CardManagementViewModel
) -> None:
    """A valid OK accepts the dialog and persists exactly one card."""
    dialog = CardFormDialog(vm, None, None)
    _fill(dialog, "Nubank", "Nu Pagamentos", "3", "10")
    dialog.on_accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    cards = take_snapshot(session_factory).cards
    assert [(c.nickname, c.bank, c.closing_day, c.due_day) for c in cards] == [
        ("Nubank", "Nu Pagamentos", 3, 10)
    ]


def test_edit_mode_opens_prefilled(
    qt_app: object, session_factory: SessionFactory, vm: CardManagementViewModel
) -> None:
    """Edit mode shows the current values of the card."""
    row = _row_of(session_factory, "Roxinho")
    dialog = CardFormDialog(vm, row, None)
    assert _values(dialog) == ("Roxinho", "Banco X", "5", "15")


def test_edit_mode_valid_update_accepts_and_persists(
    qt_app: object, session_factory: SessionFactory, vm: CardManagementViewModel
) -> None:
    """Editing then OK accepts and persists the new values for the same card."""
    row = _row_of(session_factory, "Roxinho")
    dialog = CardFormDialog(vm, row, None)
    _fill(dialog, "Roxo", "Banco Y", "6", "16")
    dialog.on_accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    cards = take_snapshot(session_factory).cards
    assert [(c.id, c.nickname, c.bank, c.closing_day, c.due_day) for c in cards] == [
        (row.id, "Roxo", "Banco Y", 6, 16)
    ]


def test_minimum_font_on_dialog_and_all_children(
    qt_app: object, vm: CardManagementViewModel
) -> None:
    """Every widget uses a font of at least 12pt (create mode)."""
    dialog = CardFormDialog(vm, None, None)
    widgets = [dialog, *dialog.findChildren(QWidget)]
    too_small = [w for w in widgets if w.font().pointSize() < MIN_POINT_SIZE]
    assert too_small == []


def test_view_sends_raw_text_and_does_not_validate(
    qt_app: object, session_factory: SessionFactory, vm: CardManagementViewModel
) -> None:
    """The view forwards raw text: the viewmodel rejects it (DB intact) or trims it."""
    before = take_snapshot(session_factory)
    dialog = CardFormDialog(vm, None, None)
    _fill(dialog, "  ", " abc ", "99", "-1")
    dialog.on_accept()
    assert dialog.error_label.text().strip() != ""
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert take_snapshot(session_factory) == before
    _fill(dialog, "  Nubank  ", "  Nu Pagamentos ", "3", "10")
    dialog.on_accept()
    cards = take_snapshot(session_factory).cards
    assert [(c.nickname, c.bank) for c in cards] == [("Nubank", "Nu Pagamentos")]


@pytest.mark.parametrize(
    ("values", "accepted"),
    [
        (("", "", "0", "40"), False),
        (("Nubank", "Nu", "0", "10"), False),
        (("Nubank", "Nu", "3", "32"), False),
        (("Nubank", "Nu", "3", "10"), True),
        (("Roxo", "Banco Y", "1", "31"), True),
    ],
)
def test_view_accepts_only_when_viewmodel_says_ok(
    qt_app: object,
    vm: CardManagementViewModel,
    values: tuple[str, str, str, str],
    accepted: bool,
) -> None:
    """accept() happens exactly when the real viewmodel returns ok."""
    dialog = CardFormDialog(vm, None, None)
    _fill(dialog, *values)
    dialog.on_accept()
    is_accepted = dialog.result() == QDialog.DialogCode.Accepted
    assert is_accepted is accepted


def test_edit_mode_delegates_to_update_with_card_id(
    qt_app: object, session_factory: SessionFactory, vm: CardManagementViewModel
) -> None:
    """In edit mode on_accept updates the card's own record and creates no new one."""
    row = _row_of(session_factory, "Roxinho")
    dialog = CardFormDialog(vm, row, None)
    dialog.on_accept()
    cards = take_snapshot(session_factory).cards
    assert [(c.id, c.nickname, c.bank, c.closing_day, c.due_day) for c in cards] == [
        (row.id, "Roxinho", "Banco X", 5, 15)
    ]
    _fill(dialog, "Roxo", "Banco Y", "6", "16")
    dialog.on_accept()
    cards = take_snapshot(session_factory).cards
    assert [(c.id, c.nickname) for c in cards] == [(row.id, "Roxo")]
