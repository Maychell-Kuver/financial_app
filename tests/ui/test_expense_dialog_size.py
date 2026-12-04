"""The expense dialog opens wide enough to be comfortable to use."""

from sqlalchemy.orm import Session, sessionmaker

from ui.appearance import EXPENSE_DIALOG_MIN_WIDTH
from ui.windows.expense_dialog import ExpenseDialog


def test_expense_dialog_has_a_minimum_width(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    dialog = ExpenseDialog(session_factory)

    assert dialog.minimumWidth() >= EXPENSE_DIALOG_MIN_WIDTH
