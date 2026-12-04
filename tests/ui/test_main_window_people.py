"""Headless Qt tests for the "Pessoas" button of MainWindow (person-registration
task 1.6, RED phase; Req 6.1, 6.2, 6.12, 6.13).

Contract assumed: ``MainWindow(people_dialog_factory=...)``, attribute
``people_button``, factory protocol ``_PeopleDialogFactory`` and failure event
``people_dialog_failed``. The only named fake is FakePeopleDialog; the
"factory raises" case uses a local function.
"""

import json
import logging

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.test_main_window import _seed_expense_for
from ui.windows.main_window import MainWindow, _PeopleDialogFactory
from ui.windows.people_dialog import PeopleDialog

_FAILURE_MESSAGE = "Não foi possível abrir o cadastro de pessoas."


class FakePeopleDialog:
    """Stand-in for PeopleDialog injected through people_dialog_factory."""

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


def _counting_factory(
    calls: list[int], dialog: FakePeopleDialog
) -> _PeopleDialogFactory:
    def factory() -> FakePeopleDialog:
        calls.append(1)
        return dialog

    return factory


def _button_order(window: MainWindow) -> list[str]:
    layout = window.launch_button.parentWidget().layout()
    items = (layout.itemAt(i).widget() for i in range(layout.count()))
    return [w.text() for w in items if w is not None and hasattr(w, "text")]


def _table_texts(window: MainWindow) -> list[list[str]]:
    return [
        [window.table.item(r, c).text() for c in range(window.table.columnCount())]
        for r in range(window.table.rowCount())
    ]


def _window_on_period(
    session_factory: sessionmaker[Session],
    people_dialog_factory: _PeopleDialogFactory | None = None,
) -> MainWindow:
    window = MainWindow(
        session_factory=session_factory, people_dialog_factory=people_dialog_factory
    )
    window.selector.year_spin.setValue(2030)
    window.selector.month_combo.setCurrentIndex(2)
    return window


def test_people_button_is_immediately_after_cards(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Req 6.1: 'Pessoas' right after 'Cartões', nothing in between."""
    window = MainWindow(session_factory=session_factory)
    window.show()

    assert window.people_button.text() == "Pessoas"
    assert window.people_button.isVisible()
    assert window.people_button.isEnabled()
    layout = window.cards_button.parentWidget().layout()
    cards_index = layout.indexOf(window.cards_button)
    assert layout.indexOf(window.people_button) == cards_index + 1
    order = _button_order(window)
    assert order.index("Pessoas") == order.index("Cartões") + 1


def test_existing_cards_position_is_unchanged(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """Req 6.13: 'Cartões' stays immediately right of 'Lançar gasto'."""
    window = MainWindow(session_factory=session_factory)
    layout = window.cards_button.parentWidget().layout()
    assert layout.indexOf(window.cards_button) == (
        layout.indexOf(window.launch_button) + 1
    )


@pytest.mark.parametrize(
    "result", [QDialog.DialogCode.Accepted, QDialog.DialogCode.Rejected]
)
def test_click_builds_and_execs_dialog_once_then_reloads(
    qt_app: object,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    result: int,
) -> None:
    """Req 6.2 + design: one factory call, one exec, period reloaded once."""
    calls: list[int] = []
    dialog = FakePeopleDialog(result=result)
    window = _window_on_period(session_factory, _counting_factory(calls, dialog))
    seen: list[tuple[int, int]] = []
    original = window._reload

    def spy(year: int, month: int) -> None:
        seen.append((year, month))
        original(year, month)

    monkeypatch.setattr(window, "_reload", spy)

    window.people_button.click()

    assert len(calls) == 1
    assert dialog.exec_calls == 1
    assert seen == [(2030, 3)]


def test_reload_shows_expense_created_while_dialog_was_open(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    def seeding_factory() -> FakePeopleDialog:
        _seed_expense_for(
            session_factory, name="Criado no diálogo", ref_month=3, ref_year=2030
        )
        return FakePeopleDialog(result=QDialog.DialogCode.Rejected)

    window = _window_on_period(session_factory, seeding_factory)
    assert window.table.rowCount() == 0

    window.people_button.click()

    assert _table_texts(window)[0][0] == "Criado no diálogo"


@pytest.mark.parametrize("raise_in", ["factory", "exec"])
def test_failure_logs_json_and_reports_in_status_bar(
    qt_app: object,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    raise_in: str,
) -> None:
    """Req 6.12: JSON log + statusBar message; window stays usable, no reload."""
    if raise_in == "factory":

        def factory() -> FakePeopleDialog:
            raise RuntimeError("factory boom")

    else:
        broken = FakePeopleDialog(error=RuntimeError("exec boom"))

        def factory() -> FakePeopleDialog:
            return broken

    window = _window_on_period(session_factory, factory)
    reloads: list[tuple[int, int]] = []
    monkeypatch.setattr(window, "_reload", lambda y, m: reloads.append((y, m)))
    window.show()

    with caplog.at_level(logging.ERROR):
        window.people_button.click()

    assert reloads == []
    assert window.isVisible()
    assert window.statusBar().currentMessage() == _FAILURE_MESSAGE
    assert window.people_button.isEnabled()
    payloads = []
    for record in caplog.records:
        try:
            payloads.append(json.loads(record.getMessage()))
        except ValueError:
            continue
    assert {"event": "people_dialog_failed", "error": "RuntimeError"} in payloads


def test_default_factory_builds_real_people_dialog_with_window_parent(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """No factory injected -> real PeopleDialog parented to the window."""
    window = MainWindow(session_factory=session_factory)
    seen: list[tuple[type, object]] = []

    def close_active_modal() -> None:
        modal = QApplication.activeModalWidget()
        seen.append((type(modal), modal.parent() if modal else None))
        if modal is not None:
            modal.reject()

    QTimer.singleShot(0, close_active_modal)
    window.people_button.click()

    assert seen == [(PeopleDialog, window)]


def test_people_button_does_not_call_other_factories(
    qt_app: object, session_factory: sessionmaker[Session]
) -> None:
    """'Pessoas' leaves the expense and cards factories untouched."""
    other_calls: list[int] = []

    def other_factory() -> FakePeopleDialog:
        other_calls.append(1)
        return FakePeopleDialog()

    window = MainWindow(
        session_factory=session_factory,
        dialog_factory=other_factory,
        cards_dialog_factory=other_factory,
        people_dialog_factory=_counting_factory([], FakePeopleDialog()),
    )

    window.people_button.click()

    assert other_calls == []
