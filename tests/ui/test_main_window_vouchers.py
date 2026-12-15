"""Headless Qt tests for the "Vales" menu action of MainWindow (voucher-card feature).

RED phase: ``MainWindow`` has no ``vouchers_action`` / ``vouchers_dialog_factory``
yet. Mirrors the "Cartões" action tests: one factory call, one ``exec``, one
reload; failures are reported in the status bar without reloading.
"""

from collections.abc import Callable

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QDialog, QMenu
from sqlalchemy.orm import Session, sessionmaker

from ui.windows.main_window import MainWindow
from ui.windows.vouchers_dialog import VouchersDialog

_FAILURE_MESSAGE = "Não foi possível abrir o cadastro de vales."


class FakeVouchersDialog:
    """Stand-in for VouchersDialog injected through vouchers_dialog_factory."""

    def __init__(
        self,
        result: int = QDialog.DialogCode.Accepted,
        error: Exception | None = None,
    ) -> None:
        self.exec_calls = 0
        self._result = result
        self._error = error

    def exec(self) -> int:
        self.exec_calls += 1
        if self._error is not None:
            raise self._error
        return self._result


def _spy_reload(monkeypatch: pytest.MonkeyPatch, window: MainWindow) -> list[tuple[int, int]]:
    seen: list[tuple[int, int]] = []
    original: Callable[[int, int], None] = window._reload

    def spy(year: int, month: int) -> None:
        seen.append((year, month))
        original(year, month)

    monkeypatch.setattr(window, "_reload", spy)
    return seen


def _window(session_factory: sessionmaker[Session], factory: Callable[[], object] | None = None
            ) -> MainWindow:
    window = MainWindow(session_factory=session_factory, vouchers_dialog_factory=factory)
    window.selector.year_spin.setValue(2030)
    window.selector.set_month(3)
    return window


def _cadastros_actions(window: MainWindow) -> list[QAction]:
    menus = {m.title().replace("&", ""): m for m in window.menuBar().findChildren(QMenu)}
    return menus["Cadastros"].actions()


def test_cadastros_menu_places_vouchers_between_cards_and_people(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)

    actions = _cadastros_actions(window)

    # "Categorias" is appended after "Pessoas" (category registration feature),
    # and "Itens" after it (expense-items feature).
    assert [a.text() for a in actions] == [
        "Cartões", "Vales", "Pessoas", "Categorias", "Itens",
    ]
    assert actions[1] is window.vouchers_action


def test_vouchers_action_is_enabled_and_has_no_shortcut(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)

    assert window.vouchers_action.isEnabled()
    assert window.vouchers_action.shortcut().isEmpty()


@pytest.mark.parametrize("result", [QDialog.DialogCode.Accepted, QDialog.DialogCode.Rejected])
def test_click_calls_factory_and_exec_once_and_reloads_the_same_period(
    qt_app: object,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    result: int,
) -> None:
    calls: list[int] = []
    dialog = FakeVouchersDialog(result=result)

    def factory() -> FakeVouchersDialog:
        calls.append(1)
        return dialog

    window = _window(session_factory, factory)
    reloads = _spy_reload(monkeypatch, window)

    window.vouchers_action.trigger()

    assert len(calls) == 1 and dialog.exec_calls == 1
    assert reloads == [(2030, 3)]


def test_factory_exception_reports_in_status_bar_without_reloading(
    qt_app: object, session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing() -> FakeVouchersDialog:
        raise RuntimeError("factory boom")

    window = _window(session_factory, failing)
    reloads = _spy_reload(monkeypatch, window)

    window.vouchers_action.trigger()

    assert reloads == []
    assert window.statusBar().currentMessage() == _FAILURE_MESSAGE
    assert window.vouchers_action.isEnabled() and window.cards_action.isEnabled()


def test_exec_exception_reports_in_status_bar_without_reloading(
    qt_app: object, session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = FakeVouchersDialog(error=RuntimeError("exec boom"))
    window = _window(session_factory, lambda: dialog)
    reloads = _spy_reload(monkeypatch, window)

    window.vouchers_action.trigger()

    assert dialog.exec_calls == 1 and reloads == []
    assert window.statusBar().currentMessage() == _FAILURE_MESSAGE


def test_default_factory_builds_real_vouchers_dialog_parented_to_the_window(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)
    seen: list[tuple[type, object]] = []

    def close_active_modal() -> None:
        modal = QApplication.activeModalWidget()
        seen.append((type(modal), modal.parent() if modal else None))
        if modal is not None:
            modal.reject()

    QTimer.singleShot(0, close_active_modal)
    window.vouchers_action.trigger()

    assert seen == [(VouchersDialog, window)]


def test_vouchers_action_does_not_touch_the_other_factories(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    other_calls: list[str] = []

    def other(name: str) -> Callable[[], FakeVouchersDialog]:
        def factory() -> FakeVouchersDialog:
            other_calls.append(name)
            return FakeVouchersDialog()
        return factory

    window = MainWindow(
        session_factory=session_factory,
        dialog_factory=other("expense"),
        cards_dialog_factory=other("cards"),
        people_dialog_factory=other("people"),
        vouchers_dialog_factory=lambda: FakeVouchersDialog(),
    )

    window.vouchers_action.trigger()

    assert other_calls == []
