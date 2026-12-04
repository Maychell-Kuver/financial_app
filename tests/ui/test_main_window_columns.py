"""Tests that the expenses table never cuts text (columns fit their content)."""

from sqlalchemy.orm import Session, sessionmaker

from PySide6.QtWidgets import QHeaderView, QTableWidgetItem

from ui.windows.main_window import MainWindow

_LONG_TEXT = "Um nome de gasto bastante comprido para testar a coluna inteira"


def _window(session_factory: sessionmaker[Session]) -> MainWindow:
    return MainWindow(session_factory=session_factory)


def test_every_column_resizes_to_its_content(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    header = _window(session_factory).table.horizontalHeader()

    modes = [header.sectionResizeMode(i) for i in range(header.count())]

    assert modes == [QHeaderView.ResizeMode.ResizeToContents] * header.count()


def test_last_column_stretches(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    header = _window(session_factory).table.horizontalHeader()

    assert header.stretchLastSection() is True


def test_long_name_and_payment_method_are_not_cut(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Regression: 'Forma de pagamento' / long names showed as 'Swile - ...'."""
    window = _window(session_factory)
    window.table.setRowCount(1)
    for column in (0, 4):
        window.table.setItem(0, column, QTableWidgetItem(_LONG_TEXT))
    window.table.resizeColumnsToContents()
    needed = window.table.fontMetrics().horizontalAdvance(_LONG_TEXT)

    assert window.table.columnWidth(0) >= needed
    assert window.table.columnWidth(4) >= needed
