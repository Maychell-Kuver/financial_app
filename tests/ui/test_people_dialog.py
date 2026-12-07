"""View tests for PeopleDialog (person-registration task 1.6, RED phase).

``ui.windows.people_dialog`` does not exist yet, so collection fails with
ImportError. Offscreen Qt against a real migrated SQLite; modal boxes are
driven with ``QTimer.singleShot(0, ...)`` on ``QApplication.activeModalWidget()``.

Contract assumed for the view (mirrors CardsDialog):
``PeopleDialog(session_factory, parent)`` exposing ``table`` (columns Nome,
Tipo, Situação, Salário líquido), ``new_button`` ("Cadastrar"), ``edit_button``
("Editar"), ``deactivate_button`` ("Desativar"), ``reactivate_button``
("Reativar"), ``close_button`` ("Fechar"), ``status_label``, ``empty_label``
and ``selected_person()``. There is no delete button (Req 6.11).

Covers Req 6.3-6.11.
"""

import logging
import os
from collections.abc import Iterator

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QWidget
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from core.domain.person import Person
from db.repositories import PersonRepository
from ui.unit_of_work import unit_of_work
from tests.ui.person_support import roles_of
from ui.windows.people_dialog import PeopleDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SessionFactory = sessionmaker[Session]
EMPTY_TEXT = "Nenhuma pessoa cadastrada."


def _seed_person(
    session_factory: SessionFactory,
    name: str,
    kind: str = "member",
    active: bool = True,
    gross: int = 500_000,
) -> int:
    can_own, can_be_debtor = roles_of(kind)
    person = Person(
        id=None,
        name=name,
        can_own=can_own,
        can_be_debtor=can_be_debtor,
        gross_salary=gross,
        salary_deductions=50_000,
        is_tither=True,
        is_offerer=True,
        offering_percent=10,
        active=active,
    )
    with unit_of_work(session_factory) as session:
        return PersonRepository(session).add_person(person)


def _active_flags(session_factory: SessionFactory) -> dict[str, int]:
    with unit_of_work(session_factory) as session:
        rows = session.execute(text("SELECT name, active FROM person"))
        return {name: active for name, active in rows}


def _run_sql(session_factory: SessionFactory, statement: str) -> None:
    with unit_of_work(session_factory) as session:
        session.execute(text(statement))


def _row_texts(dialog: PeopleDialog, row: int) -> list[str]:
    return [dialog.table.item(row, c).text() for c in range(4)]


def _click_button(modal: QWidget, label: str) -> None:
    buttons = [b for b in modal.findChildren(QPushButton) if b.text() == label]
    assert buttons, f"no button {label!r} in {type(modal).__name__}"
    buttons[0].click()


def _answer_confirmation(label: str, seen: list[str]) -> None:
    """Schedule a click on ``label`` of the confirmation box; record its text."""

    def act() -> None:
        modal = QApplication.activeModalWidget()
        assert isinstance(modal, QMessageBox)
        seen.append(modal.text())
        seen.append("|".join(b.text() for b in modal.findChildren(QPushButton)))
        _click_button(modal, label)

    QTimer.singleShot(0, act)


def _fail_to_answer_if_asked() -> list[int]:
    """Schedule a probe that records whether any modal box appeared."""
    opened: list[int] = []

    def probe() -> None:
        if QApplication.activeModalWidget() is not None:
            opened.append(1)
            QApplication.activeModalWidget().reject()

    QTimer.singleShot(0, probe)
    return opened


@pytest.fixture(autouse=True)
def _flush_pending_timers(qt_app: object) -> None:
    """Drain stray zero-delay timers so a failed test cannot leak into the next."""
    QApplication.processEvents()


@pytest.fixture
def fail_on_person_update(session_factory: SessionFactory) -> Iterator[None]:
    _run_sql(
        session_factory,
        "CREATE TRIGGER fail_person_update BEFORE UPDATE ON person "
        "BEGIN SELECT RAISE(ABORT, 'induced failure'); END",
    )
    try:
        yield
    finally:
        _run_sql(session_factory, "DROP TRIGGER IF EXISTS fail_person_update")


def test_lists_active_and_inactive_with_all_columns(
    qt_app: object, session_factory: SessionFactory
) -> None:
    """Req 6.3: one row per person with name, type, status and exact net salary."""
    _seed_person(session_factory, "Ana")
    _seed_person(session_factory, "Bia", "debtor", active=False, gross=123_456)

    dialog = PeopleDialog(session_factory)

    assert dialog.table.rowCount() == 2
    assert _row_texts(dialog, 0) == ["Ana", "Membro", "Ativa", "R$ 3.550,00"]
    # 1234,56 gross, tithe 123,456 -> 123,46 (rounded up), offering
    # (1234,56-123,46)*10% = 111,11 (rounded up), deductions 500,00 -> net 499,99
    # (contrato novo: dízimo/oferta arredondados para cima, 2 casas)
    assert _row_texts(dialog, 1) == ["Bia", "Devedor", "Inativa", "R$ 499,99"]


def test_person_with_both_roles_is_labelled_membro_e_devedor(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed_person(session_factory, "Esposa", "both")

    dialog = PeopleDialog(session_factory)

    assert _row_texts(dialog, 0)[1] == "Membro e Devedor"


def test_headers_and_buttons_are_pt_br(
    qt_app: object, session_factory: SessionFactory
) -> None:
    dialog = PeopleDialog(session_factory)
    headers = [
        dialog.table.horizontalHeaderItem(c).text()
        for c in range(dialog.table.columnCount())
    ]
    assert headers == [
        "Nome", "Tipo", "Situação", "Salário líquido", "Total Dízimo", "Total Oferta",
    ]
    assert dialog.new_button.text() == "Cadastrar"
    assert dialog.edit_button.text() == "Editar"
    assert dialog.deactivate_button.text() == "Desativar"
    assert dialog.reactivate_button.text() == "Reativar"
    assert dialog.close_button.text() == "Fechar"


def test_empty_list_shows_message_and_register_enabled(
    qt_app: object, session_factory: SessionFactory
) -> None:
    """Req 6.4: zero rows, pt-BR message, register action still available."""
    dialog = PeopleDialog(session_factory)
    assert dialog.table.rowCount() == 0
    assert not dialog.empty_label.isHidden()
    assert dialog.empty_label.text() == EMPTY_TEXT
    assert dialog.new_button.isEnabled()


def test_empty_message_hidden_when_there_are_people(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed_person(session_factory, "Ana")
    dialog = PeopleDialog(session_factory)
    assert dialog.empty_label.isHidden()


def test_no_selection_disables_row_actions(
    qt_app: object, session_factory: SessionFactory
) -> None:
    _seed_person(session_factory, "Ana")
    dialog = PeopleDialog(session_factory)
    assert dialog.selected_person() is None
    assert not dialog.edit_button.isEnabled()
    assert not dialog.deactivate_button.isEnabled()
    assert not dialog.reactivate_button.isEnabled()


def test_deactivate_enabled_only_for_active_person(
    qt_app: object, session_factory: SessionFactory
) -> None:
    """Req 6.5: Desativar for ativa, Reativar for inativa, never both."""
    _seed_person(session_factory, "Ana")
    _seed_person(session_factory, "Bia", active=False)
    dialog = PeopleDialog(session_factory)

    dialog.table.selectRow(0)
    assert dialog.edit_button.isEnabled()
    assert dialog.deactivate_button.isEnabled()
    assert not dialog.reactivate_button.isEnabled()

    dialog.table.selectRow(1)
    assert dialog.edit_button.isEnabled()
    assert not dialog.deactivate_button.isEnabled()
    assert dialog.reactivate_button.isEnabled()


def test_deactivate_asks_confirmation_naming_the_person(
    qt_app: object, session_factory: SessionFactory
) -> None:
    """Req 6.6: pt-BR box with the name and confirm/cancel options."""
    _seed_person(session_factory, "Roxinha")
    dialog = PeopleDialog(session_factory)
    dialog.table.selectRow(0)
    seen: list[str] = []
    _answer_confirmation("Cancelar", seen)

    dialog.deactivate_button.click()

    assert "Roxinha" in seen[0]
    assert set(seen[1].split("|")) == {"Confirmar", "Cancelar"}


def test_cancel_keeps_person_active_and_list_unchanged(
    qt_app: object, session_factory: SessionFactory
) -> None:
    """Req 6.7."""
    _seed_person(session_factory, "Ana")
    dialog = PeopleDialog(session_factory)
    dialog.table.selectRow(0)
    _answer_confirmation("Cancelar", [])

    dialog.deactivate_button.click()

    assert _active_flags(session_factory) == {"Ana": 1}
    assert _row_texts(dialog, 0)[2] == "Ativa"


def test_confirm_deactivates_and_updates_list(
    qt_app: object, session_factory: SessionFactory
) -> None:
    """Req 6.8: person becomes Inativa, data preserved, row shows 'Inativa'."""
    _seed_person(session_factory, "Ana")
    dialog = PeopleDialog(session_factory)
    dialog.table.selectRow(0)
    _answer_confirmation("Confirmar", [])

    dialog.deactivate_button.click()

    assert _active_flags(session_factory) == {"Ana": 0}
    assert dialog.table.rowCount() == 1
    assert _row_texts(dialog, 0) == ["Ana", "Membro", "Inativa", "R$ 3.550,00"]


def test_reactivate_needs_no_confirmation(
    qt_app: object, session_factory: SessionFactory
) -> None:
    """Req 6.9: no modal box; row becomes Ativa."""
    _seed_person(session_factory, "Ana", active=False)
    dialog = PeopleDialog(session_factory)
    dialog.table.selectRow(0)
    opened = _fail_to_answer_if_asked()

    dialog.reactivate_button.click()
    QApplication.processEvents()

    assert opened == []
    assert _active_flags(session_factory) == {"Ana": 1}
    assert _row_texts(dialog, 0)[2] == "Ativa"


def test_deactivate_failure_keeps_state_logs_json_and_shows_message(
    qt_app: object,
    session_factory: SessionFactory,
    caplog: pytest.LogCaptureFixture,
    fail_on_person_update: None,
) -> None:
    """Req 6.10: previous state kept, JSON error log, pt-BR message."""
    import json

    _seed_person(session_factory, "Ana")
    dialog = PeopleDialog(session_factory)
    dialog.table.selectRow(0)
    _answer_confirmation("Confirmar", [])

    with caplog.at_level(logging.ERROR):
        dialog.deactivate_button.click()

    assert _active_flags(session_factory) == {"Ana": 1}
    assert _row_texts(dialog, 0)[2] == "Ativa"
    assert dialog.status_label.text().strip() != ""
    payloads = []
    for record in caplog.records:
        try:
            payloads.append(json.loads(record.getMessage()))
        except ValueError:
            continue
    assert any(isinstance(p, dict) and "event" in p for p in payloads)


def test_reactivate_failure_keeps_state_and_shows_message(
    qt_app: object, session_factory: SessionFactory, fail_on_person_update: None
) -> None:
    """Req 6.10 for reactivation."""
    _seed_person(session_factory, "Ana", active=False)
    dialog = PeopleDialog(session_factory)
    dialog.table.selectRow(0)

    dialog.reactivate_button.click()

    assert _active_flags(session_factory) == {"Ana": 0}
    assert _row_texts(dialog, 0)[2] == "Inativa"
    assert dialog.status_label.text().strip() != ""


def test_no_delete_action_exists(
    qt_app: object, session_factory: SessionFactory
) -> None:
    """Req 6.11: only deactivate/reactivate, nothing named Excluir/Remover."""
    dialog = PeopleDialog(session_factory)
    labels = {b.text().lower() for b in dialog.findChildren(QPushButton)}
    assert not {label for label in labels if "excluir" in label or "remov" in label}
    assert not hasattr(dialog, "delete_button")
