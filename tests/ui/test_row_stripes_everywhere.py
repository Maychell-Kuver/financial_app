"""Every table in the app wears the same odd/even row stripes as Gastos."""

from collections.abc import Callable

import pytest
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QTableWidget, QWidget
from sqlalchemy.orm import Session, sessionmaker

from ui.widgets.content_fit_table import ContentFitTable
from ui.windows.cards_dialog import CardsDialog
from ui.windows.categories_dialog import CategoriesDialog
from ui.windows.main_window import MainWindow
from ui.windows.people_dialog import PeopleDialog
from ui.windows.reports_page import ReportsPage
from ui.windows.vouchers_dialog import VouchersDialog

_MIN_DIFF = 8  # visible
_MAX_DIFF = 60  # still subtle

SessionFactory = sessionmaker[Session]
Builder = Callable[[SessionFactory], QWidget]

_BUILDERS: dict[str, Builder] = {
    "main_window": lambda sf: MainWindow(session_factory=sf),
    "reports_page": lambda sf: ReportsPage(session_factory=sf),
    "cards_dialog": lambda sf: CardsDialog(sf),
    "categories_dialog": lambda sf: CategoriesDialog(sf),
    "people_dialog": lambda sf: PeopleDialog(sf),
    "vouchers_dialog": lambda sf: VouchersDialog(sf),
}


def _lightness_gap(table: QTableWidget) -> int:
    palette = table.palette()
    return (
        palette.color(QPalette.ColorRole.Base).lightness()
        - palette.color(QPalette.ColorRole.AlternateBase).lightness()
    )


def _assert_striped(table: QTableWidget) -> None:
    assert table.alternatingRowColors() is True, "alternatingRowColors is off"
    gap = _lightness_gap(table)
    assert _MIN_DIFF <= gap <= _MAX_DIFF, f"lightness gap {gap} not in range"


def test_content_fit_table_is_striped(qt_app: object) -> None:
    _assert_striped(ContentFitTable(0, 2))


@pytest.mark.parametrize("name", list(_BUILDERS))
def test_every_table_of_each_window_is_striped(
    qt_app: object, session_factory: SessionFactory, name: str
) -> None:
    window = _BUILDERS[name](session_factory)

    tables = window.findChildren(QTableWidget)

    assert tables, f"{name} has no table (sweep would be vacuous)"
    for table in tables:
        _assert_striped(table)
