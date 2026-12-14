"""Breathing room between the columns of the expenses table (RED-first tests).

Columns size to their content, so long texts of neighbouring columns touched
("Nubank Mah" / "Casamento" / "Maychell; Vitória"). Every cell asks for a few
extra pixels so the content-sized columns keep a minimum gap.
"""

from PySide6.QtWidgets import (
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
)
from sqlalchemy.orm import Session, sessionmaker

from ui.widgets.padded_item_delegate import CELL_EXTRA_WIDTH, PaddedItemDelegate
from ui.windows.main_window import MainWindow

_TEXT = "Maychell; Vitória"


def _table_with_text() -> QTableWidget:
    table = QTableWidget(1, 1)
    table.setItem(0, 0, QTableWidgetItem(_TEXT))
    return table


def test_extra_width_is_a_visible_gap() -> None:
    assert CELL_EXTRA_WIDTH >= 16


def test_delegate_asks_for_the_plain_width_plus_the_extra(qt_app: object) -> None:
    table = _table_with_text()
    index = table.model().index(0, 0)
    option = QStyleOptionViewItem()
    plain = QStyledItemDelegate().sizeHint(option, index)

    padded = PaddedItemDelegate().sizeHint(option, index)

    assert padded.width() == plain.width() + CELL_EXTRA_WIDTH
    assert padded.height() == plain.height()


def test_main_window_columns_keep_a_gap_after_the_text(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)
    window.table.setRowCount(1)
    window.table.setItem(0, 5, QTableWidgetItem(_TEXT))
    window.table.resizeColumnsToContents()
    text_width = window.table.fontMetrics().horizontalAdvance(_TEXT)

    assert window.table.columnWidth(5) >= text_width + CELL_EXTRA_WIDTH
