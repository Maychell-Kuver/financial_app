"""MainWindow: double click on any column of a row opens that expense's edit."""

from datetime import date

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QDialog
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import ExpenseRepository
from tests.ui.test_main_window import _seed_expense_for
from ui.unit_of_work import unit_of_work
from ui.windows.expense_dialog import ExpenseDialog
from ui.windows.main_window import MainWindow

SessionFactory = sessionmaker[Session]
COLUMNS = 8


class FakeEditDialog:
    """Named fake edit dialog: records the id, optionally renames in the DB."""

    def __init__(
        self,
        session_factory: SessionFactory,
        installment_id: int,
        outcome: QDialog.DialogCode,
        rename_to: str | None,
    ) -> None:
        self._session_factory = session_factory
        self.installment_id = installment_id
        self._outcome = outcome
        self._rename_to = rename_to

    def exec(self) -> int:
        if self._rename_to is not None:
            self._rename_all()
        return self._outcome

    def _rename_all(self) -> None:
        today = date.today()
        with unit_of_work(self._session_factory) as session:
            repo = ExpenseRepository(session)
            for expense in repo.list_by_period(today.year, today.month):
                expense.name = self._rename_to or expense.name
                repo.update(expense)


class EditFactoryRecorder:
    """Records every installment id the window asks to edit."""

    def __init__(
        self,
        session_factory: SessionFactory,
        outcome: QDialog.DialogCode = QDialog.DialogCode.Accepted,
        rename_to: str | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._outcome = outcome
        self._rename_to = rename_to
        self.ids: list[int] = []

    def __call__(self, installment_id: int) -> FakeEditDialog:
        self.ids.append(installment_id)
        return FakeEditDialog(
            self._session_factory, installment_id, self._outcome, self._rename_to
        )


def _window(
    session_factory: SessionFactory, recorder: EditFactoryRecorder
) -> MainWindow:
    today = date.today()
    _seed_expense_for(
        session_factory, name="Compra Atual", ref_month=today.month, ref_year=today.year
    )
    return MainWindow(session_factory=session_factory, edit_dialog_factory=recorder)


def test_table_is_not_editable_inline_and_selects_whole_rows(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = MainWindow(session_factory=session_factory)

    assert window.table.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers
    assert window.table.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectRows
    # Was SingleSelection; several rows can now be picked to change their status
    # at once (see test_main_window_bulk_payment.py).
    assert window.table.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection


def test_rows_carry_the_expense_and_installment_ids(
    qt_app: object, session_factory: SessionFactory
) -> None:
    today = date.today()
    window = _window(session_factory, EditFactoryRecorder(session_factory))

    rows = window._rows_for_period(today.year, today.month)

    assert rows[0].installment_id is not None
    assert rows[0].expense_id is not None


@pytest.mark.parametrize("column", range(COLUMNS))
def test_double_click_on_any_column_opens_the_edit_for_that_row(
    qt_app: object, session_factory: SessionFactory, column: int
) -> None:
    recorder = EditFactoryRecorder(session_factory)
    window = _window(session_factory, recorder)
    expected = window.table.item(0, 0).data(Qt.ItemDataRole.UserRole)

    window.table.cellDoubleClicked.emit(0, column)

    assert recorder.ids == [expected]
    assert isinstance(expected, int)


def test_accepted_edit_reloads_the_table(
    qt_app: object, session_factory: SessionFactory
) -> None:
    recorder = EditFactoryRecorder(session_factory, rename_to="Renomeada")
    window = _window(session_factory, recorder)

    window.table.cellDoubleClicked.emit(0, 2)

    assert window.table.item(0, 0).text() == "Renomeada"


def test_cancelled_edit_does_not_reload_the_table(
    qt_app: object, session_factory: SessionFactory
) -> None:
    recorder = EditFactoryRecorder(
        session_factory, outcome=QDialog.DialogCode.Rejected, rename_to="Renomeada"
    )
    window = _window(session_factory, recorder)

    window.table.cellDoubleClicked.emit(0, 0)

    assert window.table.item(0, 0).text() == "Compra Atual"


def test_default_edit_factory_builds_the_dialog_in_edit_mode(
    qt_app: object, session_factory: SessionFactory
) -> None:
    window = _window(session_factory, EditFactoryRecorder(session_factory))
    installment_id = window.table.item(0, 0).data(Qt.ItemDataRole.UserRole)

    dialog = window._default_edit_dialog_factory(installment_id)

    assert isinstance(dialog, ExpenseDialog)
    assert dialog.name_edit.text() == "Compra Atual"
