"""Headless Qt tests for the "Itens" menu action of MainWindow.

Contract: ``MainWindow(items_dialog_factory=...)``, attribute ``items_action``
(last item of ``Cadastros``), factory protocol ``_ItemsDialogFactory`` and the
failure event ``items_dialog_failed``.
"""

import json
import logging

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QMenu
from sqlalchemy.orm import Session, sessionmaker

from ui.windows.items_catalog_dialog import ItemsCatalogDialog
from ui.windows.main_window import MainWindow, _ItemsDialogFactory

_FAILURE_MESSAGE = "Não foi possível abrir o cadastro de itens."


class FakeItemsDialog:
    """Stand-in for ItemsCatalogDialog injected through items_dialog_factory."""

    def __init__(self, error: Exception | None = None) -> None:
        self.exec_calls: int = 0
        self._error = error

    def exec(self) -> int:
        self.exec_calls += 1
        if self._error is not None:
            raise self._error
        return QDialog.DialogCode.Rejected


def test_items_action_is_the_last_item_of_cadastros(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)
    menus = {m.title().replace("&", ""): m for m in window.menuBar().findChildren(QMenu)}

    actions = menus["Cadastros"].actions()

    assert [a.text() for a in actions] == [
        "Cartões", "Vales", "Pessoas", "Categorias", "Itens",
    ]
    assert actions[4] is window.items_action
    assert window.items_action.isEnabled()


def test_click_builds_and_execs_the_dialog_once(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    calls: list[int] = []
    dialog = FakeItemsDialog()

    def factory() -> FakeItemsDialog:
        calls.append(1)
        return dialog

    window = MainWindow(session_factory=session_factory, items_dialog_factory=factory)

    window.items_action.trigger()

    assert len(calls) == 1 and dialog.exec_calls == 1


@pytest.mark.parametrize("raise_in", ["factory", "exec"])
def test_failure_logs_json_and_reports_in_status_bar(
    qt_app: object,
    session_factory: sessionmaker[Session],
    caplog: pytest.LogCaptureFixture,
    raise_in: str,
) -> None:
    broken = FakeItemsDialog(error=RuntimeError("exec boom"))

    def factory() -> FakeItemsDialog:
        if raise_in == "factory":
            raise RuntimeError("factory boom")
        return broken

    window = MainWindow(session_factory=session_factory, items_dialog_factory=factory)
    window.show()

    with caplog.at_level(logging.ERROR):
        window.items_action.trigger()

    assert window.statusBar().currentMessage() == _FAILURE_MESSAGE
    payloads = []
    for record in caplog.records:
        try:
            payloads.append(json.loads(record.getMessage()))
        except ValueError:
            continue
    assert {"event": "items_dialog_failed", "error": "RuntimeError"} in payloads


def test_default_factory_builds_the_real_dialog_with_the_window_as_parent(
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
    window.items_action.trigger()

    assert seen == [(ItemsCatalogDialog, window)]


def test_factory_protocol_is_importable() -> None:
    assert _ItemsDialogFactory is not None
