"""Odd rows (1, 3, 5...) must be lighter than even rows in the expenses table."""

import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QTableWidget
from sqlalchemy.orm import Session, sessionmaker

from ui.appearance import apply_row_stripes
from ui.windows.main_window import MainWindow

_MIN_DIFF = 8  # visible
_MAX_DIFF = 60  # still subtle


def _table_with_base(color: QColor) -> QTableWidget:
    table = QTableWidget(2, 1)
    palette = table.palette()
    palette.setColor(QPalette.ColorRole.Base, color)
    table.setPalette(palette)
    return table


def _lightness_gap(table: QTableWidget) -> int:
    palette = table.palette()
    return (
        palette.color(QPalette.ColorRole.Base).lightness()
        - palette.color(QPalette.ColorRole.AlternateBase).lightness()
    )


@pytest.mark.parametrize("base", [QColor("#2b2b2b"), QColor("#ffffff")])
def test_alternating_row_colors_are_enabled(qt_app: object, base: QColor) -> None:
    table = _table_with_base(base)

    apply_row_stripes(table)

    assert table.alternatingRowColors() is True


@pytest.mark.parametrize(
    "base", [QColor("#2b2b2b"), QColor("#ffffff")], ids=["dark", "light"]
)
def test_odd_rows_are_lighter_by_a_subtle_visible_gap(
    qt_app: object, base: QColor
) -> None:
    table = _table_with_base(base)

    apply_row_stripes(table)

    assert _MIN_DIFF <= _lightness_gap(table) <= _MAX_DIFF


def test_main_window_table_uses_the_stripes(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    table = MainWindow(session_factory=session_factory).table

    assert table.alternatingRowColors() is True
    assert _MIN_DIFF <= _lightness_gap(table) <= _MAX_DIFF
