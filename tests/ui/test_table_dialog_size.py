"""Every table dialog opens sized to its columns and rows (capped at the screen).

Opened like the main window does (with a parent, then shown): a parented
dialog starts at Qt's 100x30 placeholder, which made the dialogs open with no
visible rows and a horizontal scrollbar.
"""

from collections.abc import Callable

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QDialog, QTableWidget, QWidget
from sqlalchemy.orm import Session, sessionmaker

from db.repositories import CategoryRepository
from tests.ui.card_support import seed_card
from tests.ui.person_support import seed_person
from tests.ui.voucher_support import seed_voucher
from ui.unit_of_work import unit_of_work
from ui.windows.cards_dialog import CardsDialog
from ui.windows.categories_dialog import CategoriesDialog
from ui.windows.people_dialog import PeopleDialog
from ui.windows.vouchers_dialog import VouchersDialog

SessionFactory = sessionmaker[Session]
Seeder = Callable[[SessionFactory, str], None]
ROW_COUNT = 10


def _seed_card(session_factory: SessionFactory, name: str) -> None:
    seed_card(session_factory, name, bank=f"Banco do {name}")


def _seed_category(session_factory: SessionFactory, name: str) -> None:
    with unit_of_work(session_factory) as session:
        CategoryRepository(session).add(name=name, requires_debtor=False)


def _seed_person(session_factory: SessionFactory, name: str) -> None:
    seed_person(session_factory, name, gross_salary=484_848, is_tither=True)


def _seed_voucher(session_factory: SessionFactory, name: str) -> None:
    owner = seed_person(session_factory, f"Dono de {name}")
    seed_voucher(session_factory, name, owner, terms=((2020, 1, 84_000, 1),))


DIALOGS: list[tuple[type[QDialog], Seeder]] = [
    (CardsDialog, _seed_card),
    (CategoriesDialog, _seed_category),
    (PeopleDialog, _seed_person),
    (VouchersDialog, _seed_voucher),
]
IDS = [dialog.__name__ for dialog, _ in DIALOGS]


def _shown_like_the_app(
    dialog_class: type[QDialog], session_factory: SessionFactory
) -> QDialog:
    main_window = QWidget()
    dialog = dialog_class(session_factory, parent=main_window)
    dialog.show()
    QCoreApplication.processEvents()
    dialog._test_parent = main_window  # keep the parent alive during the test
    return dialog


def _table(dialog: QDialog) -> QTableWidget:
    return dialog.table  # type: ignore[attr-defined]


def _seed_rows(seeder: Seeder, session_factory: SessionFactory, name: str) -> None:
    for number in range(ROW_COUNT):
        seeder(session_factory, f"{name} {number}")


def _width_needed_by_columns(dialog: QDialog) -> int:
    table = _table(dialog)
    margins = dialog.layout().contentsMargins()
    return (
        table.horizontalHeader().length()
        + table.verticalHeader().sizeHint().width()
        + 2 * table.frameWidth()
        + margins.left()
        + margins.right()
    )


def _screen_width_for_content(dialog: QDialog) -> int:
    """Work-area width minus the window frame (the most the dialog can take)."""
    frame = dialog.frameGeometry().width() - dialog.geometry().width()
    return dialog.screen().availableGeometry().width() - frame


@pytest.mark.parametrize(("dialog_class", "seeder"), DIALOGS, ids=IDS)
def test_opens_showing_every_column_when_they_fit_the_screen(
    qt_app: object, session_factory: SessionFactory,
    dialog_class: type[QDialog], seeder: Seeder,
) -> None:
    _seed_rows(seeder, session_factory, "Swile - Alimentação")

    dialog = _shown_like_the_app(dialog_class, session_factory)

    if _width_needed_by_columns(dialog) <= _screen_width_for_content(dialog):
        assert not _table(dialog).horizontalScrollBar().isVisible()
    else:  # too wide for this screen: take all of it and let the table scroll
        assert dialog.width() == _screen_width_for_content(dialog)


@pytest.mark.parametrize(("dialog_class", "seeder"), DIALOGS, ids=IDS)
def test_short_content_shows_every_column(
    qt_app: object, session_factory: SessionFactory,
    dialog_class: type[QDialog], seeder: Seeder,
) -> None:
    seeder(session_factory, "Ana")

    dialog = _shown_like_the_app(dialog_class, session_factory)

    assert dialog.width() >= min(
        _width_needed_by_columns(dialog), _screen_width_for_content(dialog)
    )


@pytest.mark.parametrize(("dialog_class", "seeder"), DIALOGS, ids=IDS)
def test_opens_showing_every_row(
    qt_app: object, session_factory: SessionFactory,
    dialog_class: type[QDialog], seeder: Seeder,
) -> None:
    _seed_rows(seeder, session_factory, "Item")

    dialog = _shown_like_the_app(dialog_class, session_factory)

    table = _table(dialog)
    assert table.viewport().height() >= table.verticalHeader().length()
    assert not table.verticalScrollBar().isVisible()


@pytest.mark.parametrize(("dialog_class", "seeder"), DIALOGS, ids=IDS)
def test_never_opens_wider_than_the_screen(
    qt_app: object, session_factory: SessionFactory,
    dialog_class: type[QDialog], seeder: Seeder,
) -> None:
    seeder(session_factory, "Nome muito comprido " * 40)

    dialog = _shown_like_the_app(dialog_class, session_factory)

    available = dialog.screen().availableGeometry()
    assert dialog.frameGeometry().width() <= available.width()
