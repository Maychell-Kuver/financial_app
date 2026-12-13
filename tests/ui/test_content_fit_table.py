"""Tests for ContentFitTable: columns as wide as their longest text."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QTableWidgetItem

from ui.widgets.content_fit_table import ContentFitTable, shrunk_widths

_LONG_TEXT = "Um nome de categoria bastante comprido para testar a coluna"
_HEADERS = ("Nome", "Valor")
_TABLES: list[ContentFitTable] = []  # keeps shown tables alive until the end


def _table(rows: list[tuple[str, str]], width: int = 900) -> ContentFitTable:
    table = ContentFitTable(0, len(_HEADERS))
    table.setHorizontalHeaderLabels(list(_HEADERS))
    table.resize(width, 300)
    table.show()  # the viewport only has its real width once shown
    _fill(table, rows)
    _TABLES.append(table)
    return table


def _fill(table: ContentFitTable, rows: list[tuple[str, str]]) -> None:
    table.setRowCount(len(rows))
    for row, texts in enumerate(rows):
        for column, text in enumerate(texts):
            table.setItem(row, column, QTableWidgetItem(text))
    table.fit_columns()


def _total_width(table: ContentFitTable) -> int:
    return sum(table.columnWidth(c) for c in range(table.columnCount()))


def test_column_is_at_least_as_wide_as_its_longest_text(qt_app: object) -> None:
    table = _table([(_LONG_TEXT, "R$ 1,00")], width=3000)  # room to spare

    needed = table.fontMetrics().horizontalAdvance(_LONG_TEXT)

    assert table.columnWidth(0) >= needed


def test_header_text_counts_for_the_width(qt_app: object) -> None:
    table = ContentFitTable(0, 1)
    table.setHorizontalHeaderLabels(["Um cabeçalho bem comprido de coluna"])
    table.resize(900, 300)
    table.fit_columns()

    needed = table.fontMetrics().horizontalAdvance("Um cabeçalho bem comprido de coluna")

    assert table.columnWidth(0) >= needed


def test_last_column_does_not_stretch(qt_app: object) -> None:
    table = _table([("a", "b")], width=900)

    assert table.horizontalHeader().stretchLastSection() is False
    assert _total_width(table) < table.viewport().width()


def test_wide_content_is_shrunk_to_the_viewport(qt_app: object) -> None:
    table = _table([(_LONG_TEXT, _LONG_TEXT)], width=300)

    assert _total_width(table) <= table.viewport().width()


def test_horizontal_scrollbar_is_always_off(qt_app: object) -> None:
    table = _table([("a", "b")])

    assert table.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff


def test_text_is_elided_on_the_right(qt_app: object) -> None:
    table = _table([("a", "b")])

    assert table.textElideMode() == Qt.TextElideMode.ElideRight


def test_refits_when_the_table_is_resized(qt_app: object) -> None:
    table = _table([(_LONG_TEXT, _LONG_TEXT)], width=300)
    narrow_total = _total_width(table)

    table.resize(1600, 300)
    table.resizeEvent(QResizeEvent(table.size(), table.size()))

    assert _total_width(table) > narrow_total


def test_refits_after_the_rows_are_refilled(qt_app: object) -> None:
    table = _table([("a", "b")])
    short_width = table.columnWidth(0)

    _fill(table, [(_LONG_TEXT, "b")])

    assert table.columnWidth(0) > short_width


def test_shrunk_widths_keeps_natural_when_it_fits() -> None:
    assert shrunk_widths([100, 50], available=200) == [100, 50]


def test_shrunk_widths_scales_proportionally_when_too_wide() -> None:
    assert shrunk_widths([300, 100], available=200) == [150, 50]


def test_shrunk_widths_never_exceeds_available() -> None:
    result = shrunk_widths([333, 333, 334], available=100)

    assert sum(result) <= 100


def test_shrunk_widths_handles_no_columns() -> None:
    assert shrunk_widths([], available=100) == []
