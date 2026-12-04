"""View tests for VouchersDialog and VoucherFormDialog (offscreen Qt, real SQLite).

RED phase: ``ui.windows.vouchers_dialog`` / ``voucher_form_dialog`` do not
exist yet. Modal boxes are driven with ``QTimer.singleShot(0, ...)`` acting on
``QApplication.activeModalWidget()``, like the cards dialog tests. The clock is
injected so the "term in force" shown in the table is deterministic.
"""

import os
from datetime import date
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)
from sqlalchemy.orm import Session, sessionmaker

from db.session import create_db_engine, create_session_factory

from tests.ui.person_support import InducedFailure, seed_person
from tests.ui.voucher_support import (
    reset_voucher_tables,
    seed_expense_for,
    seed_voucher,
    take_voucher_snapshot,
)
from ui.dto import VoucherRow
from ui.viewmodels.voucher_management import VoucherManagementViewModel
from ui.windows.voucher_form_dialog import VoucherFormDialog
from ui.windows.vouchers_dialog import VouchersDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SessionFactory = sessionmaker[Session]
TODAY = date(2026, 12, 15)
MIN_FONT_POINT_SIZE = 12
CREATE_LABELS = [
    "Apelido",
    "Dono",
    "Valor da recarga (R$)",
    "Dia da recarga",
    "Válido desde (MM/AAAA)",
]
EDIT_LABELS = [
    "Apelido",
    "Dono",
    "Valor da recarga (R$)",
    "Dia da recarga",
    "Alteração da recarga",
    "Válido desde (MM/AAAA)",
]


def _click_button(modal: QWidget, text: str) -> None:
    buttons = [b for b in modal.findChildren(QPushButton) if b.text() == text]
    assert buttons, f"no button {text!r} in {type(modal).__name__}"
    buttons[0].click()


def _answer_confirmation(label: str, seen: list[str]) -> None:
    def act() -> None:
        modal = QApplication.activeModalWidget()
        assert isinstance(modal, QMessageBox)
        seen.append(modal.text())
        _click_button(modal, label)

    QTimer.singleShot(0, act)


def _select_owner(dialog: VoucherFormDialog, owner_id: int) -> None:
    index = dialog.owner_combo.findData(owner_id)
    assert index >= 0, f"owner {owner_id} not offered"
    dialog.owner_combo.setCurrentIndex(index)


def _fill(dialog: VoucherFormDialog, nickname: str, owner_id: int,
          amount: str, day: str, valid_from: str | None = None) -> None:
    dialog.nickname_edit.setText(nickname)
    _select_owner(dialog, owner_id)
    dialog.amount_edit.setText(amount)
    dialog.recharge_day_edit.setText(day)
    if valid_from is not None:
        dialog.valid_from_edit.setText(valid_from)


@pytest.fixture
def vm(session_factory: SessionFactory) -> VoucherManagementViewModel:
    reset_voucher_tables(session_factory)
    return VoucherManagementViewModel(session_factory, today=lambda: TODAY)


@pytest.fixture
def owner(session_factory: SessionFactory, vm: VoucherManagementViewModel) -> int:
    return seed_person(session_factory, "Sueli")


def _row(session_factory: SessionFactory, vm: VoucherManagementViewModel,
         nickname: str, owner_id: int) -> VoucherRow:
    seed_voucher(session_factory, nickname, owner_id)
    return next(r for r in vm.list_vouchers() if r.nickname == nickname)


# ============================================================ VouchersDialog


def _new_list(session_factory: SessionFactory) -> VouchersDialog:
    return VouchersDialog(session_factory, today=lambda: TODAY)


def test_list_headers_buttons_and_title_are_pt_br(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel
) -> None:
    dialog = _new_list(session_factory)

    headers = [dialog.table.horizontalHeaderItem(c).text()
               for c in range(dialog.table.columnCount())]
    assert headers == ["Apelido", "Dono", "Recarga", "Dia da recarga"]
    assert dialog.windowTitle() == "Vales"
    assert dialog.new_button.text() == "Novo vale"
    assert dialog.edit_button.text() == "Editar"
    assert dialog.delete_button.text() == "Excluir"
    assert dialog.close_button.text() == "Fechar"


def test_rows_show_owner_and_term_in_force_sorted_by_nickname(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    seed_voucher(session_factory, "Zeta", owner, ((2026, 12, 80_000, 5),))
    seed_voucher(session_factory, "alfa", owner, ((2026, 1, 1_050, 31), (2027, 1, 9_999, 1)))

    dialog = _new_list(session_factory)

    rows = [[dialog.table.item(r, c).text() for c in range(4)]
            for r in range(dialog.table.rowCount())]
    assert rows == [
        ["alfa", "Sueli", "R$ 10,50", "31"],
        ["Zeta", "Sueli", "R$ 800,00", "5"],
    ]


def test_voucher_without_a_term_in_force_shows_dashes(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    seed_voucher(session_factory, "Futuro", owner, ((2027, 3, 95_000, 8),))

    dialog = _new_list(session_factory)

    assert [dialog.table.item(0, c).text() for c in (2, 3)] == ["—", "—"]


def test_edit_and_delete_need_a_selection(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    seed_voucher(session_factory, "Alelo", owner)
    dialog = _new_list(session_factory)

    assert dialog.new_button.isEnabled()
    assert not dialog.edit_button.isEnabled() and not dialog.delete_button.isEnabled()

    dialog.table.selectRow(0)

    assert dialog.edit_button.isEnabled() and dialog.delete_button.isEnabled()
    assert dialog.selected_voucher().nickname == "Alelo"


def test_delete_after_confirmation_removes_the_voucher(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    seed_voucher(session_factory, "Alelo", owner)
    dialog = _new_list(session_factory)
    dialog.table.selectRow(0)
    seen: list[str] = []
    _answer_confirmation("Confirmar", seen)

    dialog.delete_button.click()

    assert seen == ["Excluir o vale 'Alelo'?"]
    assert dialog.table.rowCount() == 0
    assert take_voucher_snapshot(session_factory).vouchers == []


def test_delete_cancelled_keeps_the_voucher(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    seed_voucher(session_factory, "Alelo", owner)
    dialog = _new_list(session_factory)
    dialog.table.selectRow(0)
    _answer_confirmation("Cancelar", [])
    before = take_voucher_snapshot(session_factory)

    dialog.delete_button.click()

    assert dialog.table.rowCount() == 1
    assert take_voucher_snapshot(session_factory) == before


def test_delete_blocked_by_expenses_shows_the_reason(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    voucher = seed_voucher(session_factory, "Usado", owner)
    seed_expense_for(session_factory, voucher.payment_method_id)
    dialog = _new_list(session_factory)
    dialog.table.selectRow(0)
    _answer_confirmation("Confirmar", [])

    dialog.delete_button.click()

    assert dialog.table.rowCount() == 1
    assert "1 gasto vinculado" in dialog.status_label.text()


def test_new_button_opens_the_form_and_reloads_after_ok(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    dialog = _new_list(session_factory)

    def act() -> None:
        modal = QApplication.activeModalWidget()
        assert isinstance(modal, VoucherFormDialog)
        _fill(modal, "Alelo", owner, "800,00", "5")
        _click_button(modal, "OK")

    QTimer.singleShot(0, act)
    dialog.new_button.click()

    assert dialog.table.rowCount() == 1
    assert dialog.table.item(0, 0).text() == "Alelo"


def test_load_failure_shows_message_in_status_label(qt_app: object, tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'unmigrated.db'}")
    try:
        dialog = VouchersDialog(create_session_factory(engine))
        assert dialog.status_label.text() == "Não foi possível carregar os vales."
    finally:
        engine.dispose()


def test_dialog_font_is_at_least_12pt(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel
) -> None:
    assert _new_list(session_factory).font().pointSize() >= MIN_FONT_POINT_SIZE


# ======================================================== VoucherFormDialog


def _labels(dialog: VoucherFormDialog) -> list[str]:
    layout = dialog.findChild(QFormLayout)
    assert layout is not None
    return [layout.itemAt(r, QFormLayout.ItemRole.LabelRole).widget().text()
            for r in range(layout.rowCount())]


def test_create_form_labels_defaults_and_title(
    qt_app: object, vm: VoucherManagementViewModel, owner: int
) -> None:
    dialog = VoucherFormDialog(vm, None)

    assert dialog.windowTitle() == "Novo vale"
    assert _labels(dialog) == CREATE_LABELS
    assert isinstance(dialog.nickname_edit, QLineEdit)
    assert isinstance(dialog.owner_combo, QComboBox)
    assert dialog.valid_from_edit.text() == "12/2026"
    assert dialog.mode_combo is None
    assert dialog.error_label.text() == ""


def test_owner_combo_offers_only_active_members(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel
) -> None:
    seed_person(session_factory, "Ana")
    seed_person(session_factory, "Devedor", type="debtor")
    seed_person(session_factory, "Inativa", active=False)

    dialog = VoucherFormDialog(vm, None)

    names = [dialog.owner_combo.itemText(i) for i in range(dialog.owner_combo.count())]
    assert names == ["Ana"]


@pytest.mark.parametrize(
    "values",
    [
        ("", "800,00", "5", "12/2026"),
        ("Alelo", "0", "5", "12/2026"),
        ("Alelo", "abc", "5", "12/2026"),
        ("Alelo", "800,00", "0", "12/2026"),
        ("Alelo", "800,00", "32", "12/2026"),
        ("Alelo", "800,00", "5", "13/2026"),
    ],
)
def test_invalid_values_keep_dialog_open_and_preserve_fields(
    qt_app: object,
    session_factory: SessionFactory,
    vm: VoucherManagementViewModel,
    owner: int,
    values: tuple[str, str, str, str],
) -> None:
    before = take_voucher_snapshot(session_factory)
    dialog = VoucherFormDialog(vm, None)
    nickname, amount, day, valid_from = values
    _fill(dialog, nickname, owner, amount, day, valid_from)

    dialog.on_accept()

    assert dialog.result() != QDialog.DialogCode.Accepted
    assert (dialog.nickname_edit.text(), dialog.amount_edit.text(),
            dialog.recharge_day_edit.text(), dialog.valid_from_edit.text()) == values
    assert dialog.error_label.text().strip() != ""
    assert take_voucher_snapshot(session_factory) == before


def test_valid_create_accepts_and_persists(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    dialog = VoucherFormDialog(vm, None)
    _fill(dialog, "Alelo", owner, "800,00", "5")

    dialog.on_accept()

    assert dialog.result() == QDialog.DialogCode.Accepted
    snap = take_voucher_snapshot(session_factory)
    assert [v[3] for v in snap.vouchers] == ["Alelo"]
    assert snap.terms[0][2:] == (2026, 12, 80_000, 5)


def test_persistence_failure_keeps_dialog_open_with_message(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    dialog = VoucherFormDialog(vm, None)
    _fill(dialog, "Alelo", owner, "800,00", "5")

    with InducedFailure(session_factory, "INSERT", "voucher_card"):
        dialog.on_accept()

    assert dialog.result() != QDialog.DialogCode.Accepted
    assert dialog.error_label.text().strip() != ""
    assert take_voucher_snapshot(session_factory).payment_methods == []


def test_edit_form_prefills_values_and_offers_both_modes(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    row = _row(session_factory, vm, "Alelo", owner)

    dialog = VoucherFormDialog(vm, row)

    assert dialog.windowTitle() == "Editar vale"
    assert _labels(dialog) == EDIT_LABELS
    assert dialog.nickname_edit.text() == "Alelo"
    assert dialog.owner_combo.currentData() == owner
    assert dialog.amount_edit.text() == "800,00"
    assert dialog.recharge_day_edit.text() == "5"
    modes = [(dialog.mode_combo.itemText(i), dialog.mode_combo.itemData(i))
             for i in range(dialog.mode_combo.count())]
    assert modes == [
        ("Corrigir vigência atual", "correct_current"),
        ("Nova a partir do mês", "new_from_month"),
    ]


def test_valid_from_is_shown_only_in_new_from_month_mode(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    dialog = VoucherFormDialog(vm, _row(session_factory, vm, "Alelo", owner))

    assert not dialog.valid_from_edit.isVisibleTo(dialog)

    dialog.mode_combo.setCurrentIndex(1)

    assert dialog.valid_from_edit.isVisibleTo(dialog)


def test_edit_in_correct_current_mode_changes_the_term_in_force(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    dialog = VoucherFormDialog(vm, _row(session_factory, vm, "Alelo", owner))
    dialog.amount_edit.setText("850,00")

    dialog.on_accept()

    assert dialog.result() == QDialog.DialogCode.Accepted
    assert [t[2:] for t in take_voucher_snapshot(session_factory).terms] == [
        (2026, 12, 85_000, 5)
    ]


def test_edit_in_new_from_month_mode_adds_a_term(
    qt_app: object, session_factory: SessionFactory, vm: VoucherManagementViewModel, owner: int
) -> None:
    dialog = VoucherFormDialog(vm, _row(session_factory, vm, "Alelo", owner))
    dialog.mode_combo.setCurrentIndex(1)
    dialog.amount_edit.setText("900,00")
    dialog.valid_from_edit.setText("01/2027")

    dialog.on_accept()

    assert dialog.result() == QDialog.DialogCode.Accepted
    assert [t[2:] for t in take_voucher_snapshot(session_factory).terms] == [
        (2026, 12, 80_000, 5), (2027, 1, 90_000, 5),
    ]


def test_form_font_is_at_least_12pt(
    qt_app: object, vm: VoucherManagementViewModel, owner: int
) -> None:
    assert VoucherFormDialog(vm, None).font().pointSize() >= MIN_FONT_POINT_SIZE
