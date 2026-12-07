"""The people dialog opens wide enough to show every column without scrolling.

Contract (user request): wide enough for every column *as long as it fits the
screen*; past that, the dialog takes the screen width and the table scrolls.
"""

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QWidget
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from ui.windows.people_dialog import PeopleDialog


def _width_needed_by_columns(dialog: PeopleDialog) -> int:
    table = dialog.table
    margins = dialog.layout().contentsMargins()
    return (
        table.horizontalHeader().length()
        + table.verticalHeader().sizeHint().width()
        + 2 * table.frameWidth()
        + margins.left()
        + margins.right()
    )


def _expected_width(dialog: PeopleDialog) -> int:
    """Every column, capped at the work area minus the window frame."""
    frame = dialog.frameGeometry().width() - dialog.geometry().width()
    room = dialog.screen().availableGeometry().width() - frame
    return min(_width_needed_by_columns(dialog), room)


def test_opens_wide_enough_for_every_column(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_person(
        session_factory, "Maria da Conceição Aparecida dos Santos",
        gross_salary=1_234_567, is_tither=True, is_offerer=True, offering_percent=10,
    )

    dialog = PeopleDialog(session_factory)

    assert dialog.width() >= _expected_width(dialog)


def test_opens_wide_enough_without_people(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    dialog = PeopleDialog(session_factory)

    assert dialog.width() >= _expected_width(dialog)


def _shown_like_the_app(session_factory: sessionmaker[Session]) -> PeopleDialog:
    """Open the dialog as the main window does: with a parent, then shown.

    With a parent, Qt starts the widget at 100x30 before it is shown; without
    one it starts at 640x480, which hid the "opens too short" bug.
    """
    main_window = QWidget()
    dialog = PeopleDialog(session_factory, parent=main_window)
    dialog.show()
    QCoreApplication.processEvents()
    dialog._test_parent = main_window  # keep the parent alive during the test
    return dialog


def test_shown_dialog_has_no_horizontal_scrollbar_when_it_fits(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    seed_person(
        session_factory, "Gabriela da Rosa Machado",
        gross_salary=484_848, is_tither=True, is_offerer=True, offering_percent=5,
    )

    dialog = _shown_like_the_app(session_factory)

    if _width_needed_by_columns(dialog) <= _expected_width(dialog):
        assert not dialog.table.horizontalScrollBar().isVisible()
    else:  # wider than this screen: the dialog takes all of it
        assert dialog.width() == _expected_width(dialog)


def test_shown_dialog_displays_every_row_without_scrolling(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    for number in range(10):
        seed_person(session_factory, f"Pessoa {number}", gross_salary=100_000)

    dialog = _shown_like_the_app(session_factory)

    rows_height = dialog.table.verticalHeader().length()
    assert dialog.table.viewport().height() >= rows_height
    assert not dialog.table.verticalScrollBar().isVisible()


def test_growing_content_widens_the_dialog_on_reload(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    dialog = PeopleDialog(session_factory)
    seed_person(session_factory, "Nome extremamente longo " * 4)

    dialog.reload()

    assert dialog.width() >= _expected_width(dialog)
