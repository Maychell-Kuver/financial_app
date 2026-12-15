"""MainWindow: change the status of several selected rows at once.

The buttons above the table and the right-click menu act on every selected row;
a rateio summary row stands for all its parts, an expanded part only for itself.
"""

from dataclasses import replace

from PySide6.QtCore import QItemSelectionModel
from PySide6.QtWidgets import QAbstractItemView
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import ExpenseRepository, InstallmentRepository
from tests.ui.creditor_support import payments_of, seed_debt
from ui.unit_of_work import unit_of_work
from ui.windows.main_window import MainWindow

SessionFactory = sessionmaker[Session]
RATEIO_GROUP = 900


def _window(session_factory: SessionFactory) -> MainWindow:
    window = MainWindow(session_factory=session_factory)
    window.selector.year_spin.setValue(2037)
    window.selector.set_month(1)
    return window


def _select_rows(window: MainWindow, rows: list[int]) -> None:
    window.table.clearSelection()
    flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
    for row in rows:
        index = window.table.model().index(row, 0)
        window.table.selectionModel().select(index, flags)


def _seed_rateio(session_factory: SessionFactory) -> list[int]:
    """Two one-installment debts joined in one rateio; return their installment ids."""
    ids = [seed_debt(session_factory, name=n, months=(1,))[0] for n in ("Casa A", "Casa B")]
    with unit_of_work(session_factory) as session:
        for installment_id in ids:
            installment = InstallmentRepository(session).get(installment_id)
            expenses = ExpenseRepository(session)
            expense = expenses.get(installment.expense_id)
            expenses.update(replace(expense, group_id=RATEIO_GROUP))
    return ids


def _is_paid(session_factory: SessionFactory, installment_id: int) -> bool:
    return bool(payments_of(session_factory, installment_id))


def test_the_table_allows_selecting_several_rows(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_debt(session_factory, name="Luz", months=(1,))
    seed_debt(session_factory, name="Água", months=(1,))
    window = _window(session_factory)

    _select_rows(window, [0, 1])

    assert window.table.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection
    assert len(window.table.selectionModel().selectedRows()) == 2


def test_mark_paid_pays_every_selected_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    first = seed_debt(session_factory, name="Luz", months=(1,))[0]
    second = seed_debt(session_factory, name="Água", months=(1,))[0]
    window = _window(session_factory)

    _select_rows(window, [0, 1])
    window.mark_paid_action.trigger()

    assert _is_paid(session_factory, first) and _is_paid(session_factory, second)


def test_undo_reopens_every_selected_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    first = seed_debt(session_factory, name="Luz", months=(1,), paid_numbers=(1,))[0]
    second = seed_debt(session_factory, name="Água", months=(1,), paid_numbers=(1,))[0]
    window = _window(session_factory)

    _select_rows(window, [0, 1])
    window.undo_paid_action.trigger()

    assert not _is_paid(session_factory, first) and not _is_paid(session_factory, second)


def test_the_result_counts_show_in_the_status_bar(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_debt(session_factory, name="Luz", months=(1,), paid_numbers=(1,))
    seed_debt(session_factory, name="Água", months=(1,))
    window = _window(session_factory)

    _select_rows(window, [0, 1])
    window.mark_paid_action.trigger()

    assert window.statusBar().currentMessage() == "1 alterada, 1 ignorada"


def test_paying_the_rateio_summary_pays_every_part(
    qt_app: object, session_factory: SessionFactory
) -> None:
    ids = _seed_rateio(session_factory)
    window = _window(session_factory)

    _select_rows(window, [0])  # the summary row
    window.mark_paid_action.trigger()

    assert [_is_paid(session_factory, i) for i in ids] == [True, True]


def test_paying_an_expanded_part_pays_only_that_part(
    qt_app: object, session_factory: SessionFactory
) -> None:
    ids = _seed_rateio(session_factory)
    window = _window(session_factory)
    window._on_cell_clicked(0, 0)  # open the rateio: summary, part A, part B

    _select_rows(window, [2])
    window.mark_paid_action.trigger()

    assert [_is_paid(session_factory, i) for i in ids] == [False, True]


def test_buttons_above_the_table_are_disabled_without_selection(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_debt(session_factory, months=(1,))
    window = _window(session_factory)

    window.table.clearSelection()

    assert not window.payment_bar.mark_paid_button.isEnabled()
    assert not window.payment_bar.undo_paid_button.isEnabled()


def test_buttons_above_the_table_pay_the_selection(
    qt_app: object, session_factory: SessionFactory
) -> None:
    first = seed_debt(session_factory, name="Luz", months=(1,))[0]
    second = seed_debt(session_factory, name="Água", months=(1,))[0]
    window = _window(session_factory)

    _select_rows(window, [0, 1])
    assert window.payment_bar.mark_paid_button.isEnabled()
    window.payment_bar.mark_paid_button.click()

    assert _is_paid(session_factory, first) and _is_paid(session_factory, second)


def test_right_click_on_a_selected_row_keeps_the_whole_selection(
    qt_app: object, session_factory: SessionFactory
) -> None:
    seed_debt(session_factory, name="Luz", months=(1,))
    seed_debt(session_factory, name="Água", months=(1,))
    window = _window(session_factory)
    _select_rows(window, [0, 1])

    window._select_row_for_menu(1)

    assert len(window.table.selectionModel().selectedRows()) == 2


def test_right_click_outside_the_selection_selects_only_that_row(
    qt_app: object, session_factory: SessionFactory
) -> None:
    for name in ("Luz", "Água", "Gás"):
        seed_debt(session_factory, name=name, months=(1,))
    window = _window(session_factory)
    _select_rows(window, [0, 1])

    window._select_row_for_menu(2)

    assert [i.row() for i in window.table.selectionModel().selectedRows()] == [2]
