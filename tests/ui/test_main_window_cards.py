from ui.windows.main_window import _CardsDialogFactory

# Headless Qt tests for the "Cartões" button of MainWindow (Requirement 7).
# RED phase of card-management task 5.4. The only named fake is FakeCardsDialog
# (Req 10.11); the "factory raises" case uses a local function and the factory
# call count uses a local list.

from collections.abc import Callable

import pytest
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.test_main_window import _seed_expense_for

from ui.windows.cards_dialog import CardsDialog
from ui.windows.main_window import MainWindow

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog

_FAILURE_MESSAGE = "Não foi possível abrir o cadastro de cartões."


class FakeCardsDialog:
    """Stand-in for CardsDialog injected through cards_dialog_factory."""

    def __init__(
        self,
        result: int = QDialog.DialogCode.Accepted,
        error: Exception | None = None,
    ) -> None:
        self.exec_calls: int = 0
        self._result = result
        self._error = error

    def exec(self) -> int:
        self.exec_calls += 1
        if self._error is not None:
            raise self._error
        return self._result


def _table_texts(window: MainWindow) -> list[list[str]]:
    """Snapshot the table cell texts, row by row."""
    return [
        [window.table.item(r, c).text() for c in range(window.table.columnCount())]
        for r in range(window.table.rowCount())
    ]


def _counting_factory(
    calls: list[int], dialog: FakeCardsDialog
) -> _CardsDialogFactory:
    """Build a cards_dialog_factory that records each call in ``calls``."""

    def factory() -> FakeCardsDialog:
        calls.append(1)
        return dialog

    return factory


def _spy_reload(
    monkeypatch: pytest.MonkeyPatch, window: MainWindow
) -> list[tuple[int, int]]:
    """Record every (year, month) passed to the window's _reload, still reloading."""
    seen: list[tuple[int, int]] = []
    original: Callable[[int, int], None] = window._reload

    def spy(year: int, month: int) -> None:
        seen.append((year, month))
        original(year, month)

    monkeypatch.setattr(window, "_reload", spy)
    return seen


def _window_on_period(
    session_factory: sessionmaker[Session],
    cards_dialog_factory: _CardsDialogFactory | None = None,
    **kwargs: object,
) -> MainWindow:
    """Build a window selecting Março/2030 (chosen to differ from today)."""
    window = MainWindow(
        session_factory=session_factory,
        cards_dialog_factory=cards_dialog_factory,
        **kwargs,
    )
    window.selector.year_spin.setValue(2030)
    window.selector.month_combo.setCurrentIndex(2)
    return window


def test_cards_button_is_visible_enabled_and_right_of_launch(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Req 7.1: 'Cartões' sits immediately right of 'Lançar gasto'."""
    window = MainWindow(session_factory=session_factory)
    window.show()

    assert window.cards_button.text() == "Cartões"
    assert window.cards_button.isVisible()
    assert window.cards_button.isEnabled()
    launch_geo = window.launch_button.geometry()
    cards_geo = window.cards_button.geometry()
    assert cards_geo.left() >= launch_geo.right()
    assert abs(cards_geo.top() - launch_geo.top()) <= 1
    siblings = window.cards_button.parentWidget().layout()
    launch_index = siblings.indexOf(window.launch_button)
    assert siblings.indexOf(window.cards_button) == launch_index + 1


@pytest.mark.parametrize(
    "result", [QDialog.DialogCode.Accepted, QDialog.DialogCode.Rejected]
)
def test_click_calls_factory_and_exec_once_and_reloads_once(
    qt_app: object,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    result: int,
) -> None:
    """Req 7.4, 7.5: one factory call, one exec, one reload of the same period."""
    calls: list[int] = []
    dialog = FakeCardsDialog(result=result)
    window = _window_on_period(
        session_factory, _counting_factory(calls, dialog)
    )
    reloads = _spy_reload(monkeypatch, window)

    window.cards_button.click()

    assert len(calls) == 1
    assert dialog.exec_calls == 1
    assert reloads == [(2030, 3)]
    assert window.selector.selected_year() == 2030
    assert window.selector.selected_month() == 3


def test_reload_shows_expense_created_while_dialog_was_open(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Req 7.5: data changed during the dialog appears once after it closes."""

    def seeding_factory() -> FakeCardsDialog:
        _seed_expense_for(
            session_factory, name="Criado no diálogo", ref_month=3, ref_year=2030
        )
        return FakeCardsDialog(result=QDialog.DialogCode.Rejected)

    window = _window_on_period(session_factory, seeding_factory)
    assert window.table.rowCount() == 0

    window.cards_button.click()

    assert _table_texts(window)[0][0] == "Criado no diálogo"
    assert window.table.rowCount() == 1


def test_factory_exception_keeps_window_usable_and_table_unchanged(
    qt_app: object,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Req 7.6: a raising factory neither reloads nor breaks the window."""

    def failing_factory() -> FakeCardsDialog:
        raise RuntimeError("factory boom")

    window = _window_on_period(session_factory, failing_factory)
    reloads = _spy_reload(monkeypatch, window)
    before = _table_texts(window)

    window.cards_button.click()

    assert reloads == []
    assert _table_texts(window) == before
    assert window.statusBar().currentMessage() == _FAILURE_MESSAGE
    assert window.cards_button.isEnabled()
    assert window.launch_button.isEnabled()


def test_exec_exception_keeps_window_usable_and_table_unchanged(
    qt_app: object,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Req 7.6: a raising exec neither reloads nor breaks the window."""
    calls: list[int] = []
    dialog = FakeCardsDialog(error=RuntimeError("exec boom"))
    window = _window_on_period(session_factory, _counting_factory(calls, dialog))
    reloads = _spy_reload(monkeypatch, window)
    before = _table_texts(window)

    window.cards_button.click()

    assert dialog.exec_calls == 1
    assert reloads == []
    assert _table_texts(window) == before
    assert window.statusBar().currentMessage() == _FAILURE_MESSAGE
    assert window.cards_button.isEnabled()


def test_default_factory_builds_real_cards_dialog_with_window_parent(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Req 7.3: no factory injected -> real CardsDialog parented to the window."""
    window = MainWindow(session_factory=session_factory)
    seen: list[tuple[type, object]] = []

    def close_active_modal() -> None:
        modal = QApplication.activeModalWidget()
        seen.append((type(modal), modal.parent() if modal else None))
        if modal is not None:
            modal.reject()

    QTimer.singleShot(0, close_active_modal)
    window.cards_button.click()

    assert seen == [(CardsDialog, window)]


def test_cards_button_does_not_call_expense_dialog_factory(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Req 7.7: 'Cartões' leaves dialog_factory untouched."""
    expense_calls: list[int] = []

    def expense_factory() -> FakeCardsDialog:
        expense_calls.append(1)
        return FakeCardsDialog()

    window = _window_on_period(
        session_factory,
        _counting_factory([], FakeCardsDialog()),
        dialog_factory=expense_factory,
    )

    window.cards_button.click()

    assert expense_calls == []


def test_launch_button_does_not_call_cards_dialog_factory(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Req 7.7: 'Lançar gasto' leaves cards_dialog_factory untouched."""
    cards_calls: list[int] = []
    expense_dialog = FakeCardsDialog(result=QDialog.DialogCode.Rejected)
    window = _window_on_period(
        session_factory,
        _counting_factory(cards_calls, FakeCardsDialog()),
        dialog_factory=lambda: expense_dialog,
    )

    window.launch_button.click()

    assert expense_dialog.exec_calls == 1
    assert cards_calls == []
