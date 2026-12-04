"""Headless Qt tests for the "Categorias" menu action of MainWindow (RED phase).

Contract: ``MainWindow(categories_dialog_factory=...)``, attribute
``categories_action`` (last item of ``Cadastros``), factory protocol
``_CategoriesDialogFactory`` and failure event ``categories_dialog_failed``.
"""

import json
import logging

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog
from sqlalchemy.orm import Session, sessionmaker

from ui.windows.categories_dialog import CategoriesDialog
from ui.windows.main_window import MainWindow, _CategoriesDialogFactory

_FAILURE_MESSAGE = "Não foi possível abrir o cadastro de categorias."


class FakeCategoriesDialog:
    """Stand-in for CategoriesDialog injected through categories_dialog_factory."""

    def __init__(self, error: Exception | None = None) -> None:
        self.exec_calls: int = 0
        self._error = error

    def exec(self) -> int:
        self.exec_calls += 1
        if self._error is not None:
            raise self._error
        return QDialog.DialogCode.Rejected


def test_categories_action_is_visible_and_enabled(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    window = MainWindow(session_factory=session_factory)
    window.show()

    assert window.categories_action.text() == "Categorias"
    assert window.categories_action.isVisible()
    assert window.categories_action.isEnabled()


def test_click_builds_and_execs_dialog_once_then_reloads(
    qt_app: object,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []
    dialog = FakeCategoriesDialog()

    def factory() -> FakeCategoriesDialog:
        calls.append(1)
        return dialog

    window = MainWindow(
        session_factory=session_factory, categories_dialog_factory=factory
    )
    reloads: list[tuple[int, int]] = []
    original = window._reload
    monkeypatch.setattr(
        window, "_reload", lambda y, m: (reloads.append((y, m)), original(y, m))
    )

    window.categories_action.trigger()

    assert len(calls) == 1 and dialog.exec_calls == 1
    assert len(reloads) == 1


@pytest.mark.parametrize("raise_in", ["factory", "exec"])
def test_failure_logs_json_and_reports_in_status_bar(
    qt_app: object,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    raise_in: str,
) -> None:
    broken = FakeCategoriesDialog(error=RuntimeError("exec boom"))

    def factory() -> FakeCategoriesDialog:
        if raise_in == "factory":
            raise RuntimeError("factory boom")
        return broken

    window = MainWindow(
        session_factory=session_factory, categories_dialog_factory=factory
    )
    reloads: list[tuple[int, int]] = []
    monkeypatch.setattr(window, "_reload", lambda y, m: reloads.append((y, m)))
    window.show()

    with caplog.at_level(logging.ERROR):
        window.categories_action.trigger()

    assert reloads == []
    assert window.statusBar().currentMessage() == _FAILURE_MESSAGE
    payloads = []
    for record in caplog.records:
        try:
            payloads.append(json.loads(record.getMessage()))
        except ValueError:
            continue
    assert {"event": "categories_dialog_failed", "error": "RuntimeError"} in payloads


def test_default_factory_builds_real_dialog_with_window_parent(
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
    window.categories_action.trigger()

    assert seen == [(CategoriesDialog, window)]


def test_factory_protocol_is_importable() -> None:
    assert _CategoriesDialogFactory is not None
