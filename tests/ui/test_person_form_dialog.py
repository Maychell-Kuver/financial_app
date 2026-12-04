"""View tests for PersonFormDialog (person-registration task 1.6, RED phase).

``ui.windows.person_form_dialog`` does not exist yet, so collection fails with
ImportError. Runs headless (offscreen) against a real migrated SQLite.

Contract assumed for the view (mirrors CardFormDialog):
``PersonFormDialog(viewmodel, person_id, parent)`` with ``person_id=None`` for
create mode, widgets ``name_edit``, ``gross_salary_edit``,
``deductions_edit``, ``tither_check``, ``tithe_label``, ``offerer_check``,
``offering_percent_edit``, ``offering_label``, ``net_salary_label``,
``error_label`` and the handler ``on_accept()``.

Covers Req 5.1-5.11.
"""

import os
from collections.abc import Iterator

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLabel, QLineEdit
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from core.domain.person import Person
from db.repositories import PersonRepository
from ui.unit_of_work import unit_of_work
from ui.viewmodels.person_management import PersonManagementViewModel
from ui.windows.person_form_dialog import PersonFormDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SessionFactory = sessionmaker[Session]
RECALC_WAIT_MS = 250  # Req 5.6 allows up to 200 ms; wait past it


def _settle() -> None:
    """Let any coalescing timer fire, then process pending events."""
    QTest.qWait(RECALC_WAIT_MS)
    QCoreApplication.processEvents()


def _people_rows(session_factory: SessionFactory) -> list[tuple[str, int, int, int, int]]:
    with unit_of_work(session_factory) as session:
        rows = session.execute(
            text("SELECT name, can_own, can_be_debtor, gross_salary, salary_deductions FROM person")
        )
        return sorted(tuple(r) for r in rows)


def _seed_person(session_factory: SessionFactory, **overrides: object) -> int:
    fields: dict[str, object] = {
        "id": None,
        "name": "Sueli",
        "can_own": True,
        "can_be_debtor": False,
        "gross_salary": 500_000,
        "salary_deductions": 50_000,
        "is_tither": True,
        "is_offerer": True,
        "offering_percent": 10,
        "active": True,
    }
    fields.update(overrides)
    with unit_of_work(session_factory) as session:
        return PersonRepository(session).add_person(Person(**fields))


def _run_sql(session_factory: SessionFactory, statement: str) -> None:
    with unit_of_work(session_factory) as session:
        session.execute(text(statement))


def _fill(
    dialog: PersonFormDialog, name: str, gross: str = "0,00", deductions: str = "0,00"
) -> None:
    dialog.name_edit.setText(name)
    dialog.gross_salary_edit.setText(gross)
    dialog.deductions_edit.setText(deductions)


@pytest.fixture
def vm(session_factory: SessionFactory) -> PersonManagementViewModel:
    return PersonManagementViewModel(session_factory)


@pytest.fixture
def fail_on_person_insert(session_factory: SessionFactory) -> Iterator[None]:
    _run_sql(
        session_factory,
        "CREATE TRIGGER fail_person_form BEFORE INSERT ON person "
        "BEGIN SELECT RAISE(ABORT, 'induced failure'); END",
    )
    try:
        yield
    finally:
        _run_sql(session_factory, "DROP TRIGGER IF EXISTS fail_person_form")


def test_initial_state_in_create_mode(
    qt_app: object, vm: PersonManagementViewModel
) -> None:
    """Req 5.1: empty name, checkboxes off, R$ 0,00 salary and deductions."""
    dialog = PersonFormDialog(vm, None, None)
    assert dialog.name_edit.text() == ""
    assert dialog.owner_check.text() == "Membro (pode ser dono)"
    assert dialog.debtor_check.text() == "Devedor (pode ser devedor)"
    assert dialog.owner_check.isChecked()
    assert not dialog.debtor_check.isChecked()
    assert not dialog.tither_check.isChecked()
    assert not dialog.offerer_check.isChecked()
    assert dialog.tither_check.text() == "Dizimista"
    assert dialog.offerer_check.text() == "Ofertante"
    assert reais_digits(dialog.gross_salary_edit) == "0,00"
    assert reais_digits(dialog.deductions_edit) == "0,00"
    assert isinstance(dialog.net_salary_label, QLabel)
    assert dialog.error_label.text() == ""


def reais_digits(edit: QLineEdit) -> str:
    """Return the field text without the optional 'R$ ' prefix."""
    return edit.text().removeprefix("R$ ").strip()


def test_tithe_text_hidden_until_checked(
    qt_app: object, vm: PersonManagementViewModel
) -> None:
    """Req 5.2, 5.3: 'Dízimo: R$ X' appears only while Dizimista is checked."""
    dialog = PersonFormDialog(vm, None, None)
    _fill(dialog, "Ana", gross="1.234,56")
    assert dialog.tithe_label.isHidden()

    dialog.tither_check.setChecked(True)
    _settle()
    assert not dialog.tithe_label.isHidden()
    # Contrato novo (pedido do usuário): dízimo arredondado para cima em centavos.
    assert dialog.tithe_label.text() == "Dízimo: R$ 123,46"

    dialog.tither_check.setChecked(False)
    _settle()
    assert dialog.tithe_label.isHidden()


def test_user_salary_shows_values_rounded_up_to_two_decimals(
    qt_app: object, vm: PersonManagementViewModel
) -> None:
    """Dízimo e oferta sobem ao centavo; líquido sai com 2 casas."""
    dialog = PersonFormDialog(vm, None, None)
    _fill(dialog, "Ana", gross="4.848,48", deductions="480,30")
    dialog.tither_check.setChecked(True)
    dialog.offerer_check.setChecked(True)
    dialog.offering_percent_edit.setText("5")
    _settle()
    assert dialog.tithe_label.text() == "Dízimo: R$ 484,85"
    assert dialog.offering_label.text() == "Oferta: R$ 218,19"
    assert dialog.net_salary_label.text() == "R$ 3.665,14"


def test_offering_widgets_hidden_until_checked(
    qt_app: object, vm: PersonManagementViewModel
) -> None:
    """Req 5.4, 5.5: percent field and 'Oferta: R$ Y' only while Ofertante."""
    dialog = PersonFormDialog(vm, None, None)
    _fill(dialog, "Ana", gross="5.000,00")
    assert dialog.offering_percent_edit.isHidden()
    assert dialog.offering_label.isHidden()

    dialog.offerer_check.setChecked(True)
    dialog.offering_percent_edit.setText("10")
    _settle()
    assert not dialog.offering_percent_edit.isHidden()
    assert not dialog.offering_label.isHidden()
    assert dialog.offering_label.text() == "Oferta: R$ 500,00"

    dialog.offerer_check.setChecked(False)
    _settle()
    assert dialog.offering_percent_edit.isHidden()
    assert dialog.offering_label.isHidden()


def test_recalculates_all_values_on_change(
    qt_app: object, vm: PersonManagementViewModel
) -> None:
    """Req 5.6 + 2.7: tithe 500, offering 450, net 3.550 within 200 ms."""
    dialog = PersonFormDialog(vm, None, None)
    _fill(dialog, "Ana", gross="5.000,00", deductions="500,00")
    dialog.tither_check.setChecked(True)
    dialog.offerer_check.setChecked(True)
    dialog.offering_percent_edit.setText("10")
    _settle()
    assert dialog.tithe_label.text() == "Dízimo: R$ 500,00"
    assert dialog.offering_label.text() == "Oferta: R$ 450,00"
    assert dialog.net_salary_label.text() == "R$ 3.550,00"

    dialog.gross_salary_edit.setText("1.000,00")
    _settle()
    assert dialog.net_salary_label.text() == "R$ 310,00"


def test_net_salary_is_read_only_display(
    qt_app: object, vm: PersonManagementViewModel
) -> None:
    """Req 5.1: the net salary is shown in a QLabel or read-only line edit."""
    dialog = PersonFormDialog(vm, None, None)
    widget = dialog.net_salary_label
    assert isinstance(widget, QLabel) or (
        isinstance(widget, QLineEdit) and widget.isReadOnly()
    )


@pytest.mark.parametrize("bad_percent", ["abc", "101", "-1", "10,5", "", "3.5"])
def test_invalid_percent_shows_error_and_keeps_last_valid_value(
    qt_app: object, vm: PersonManagementViewModel, bad_percent: str
) -> None:
    """Req 5.7: pt-BR error; offering keeps being computed with the last valid 10."""
    dialog = PersonFormDialog(vm, None, None)
    _fill(dialog, "Ana", gross="5.000,00")
    dialog.offerer_check.setChecked(True)
    dialog.offering_percent_edit.setText("10")
    _settle()
    assert dialog.offering_label.text() == "Oferta: R$ 500,00"

    dialog.offering_percent_edit.setText(bad_percent)
    _settle()
    assert "0 a 100" in dialog.error_label.text()
    assert dialog.offering_label.text() == "Oferta: R$ 500,00"


def test_edit_mode_prefills_and_shows_calculated_values(
    qt_app: object, session_factory: SessionFactory, vm: PersonManagementViewModel
) -> None:
    """Req 5.8: stored values fill the form; tithe, offering and net are shown."""
    person_id = _seed_person(session_factory, can_own=False, can_be_debtor=True)
    dialog = PersonFormDialog(vm, person_id, None)
    _settle()
    assert dialog.name_edit.text() == "Sueli"
    assert not dialog.owner_check.isChecked()
    assert dialog.debtor_check.isChecked()
    assert reais_digits(dialog.gross_salary_edit) == "5.000,00"
    assert reais_digits(dialog.deductions_edit) == "500,00"
    assert dialog.tither_check.isChecked()
    assert dialog.offerer_check.isChecked()
    assert dialog.offering_percent_edit.text() == "10"
    assert dialog.tithe_label.text() == "Dízimo: R$ 500,00"
    assert dialog.offering_label.text() == "Oferta: R$ 450,00"
    assert dialog.net_salary_label.text() == "R$ 3.550,00"


@pytest.mark.parametrize(
    ("name", "gross", "deductions"),
    [
        ("", "100,00", "0,00"),
        ("Ana", "abc", "0,00"),
        ("Ana", "100,00", "200,00"),
    ],
)
def test_validation_failure_keeps_dialog_open_and_values(
    qt_app: object,
    session_factory: SessionFactory,
    vm: PersonManagementViewModel,
    name: str,
    gross: str,
    deductions: str,
) -> None:
    """Req 5.9: pt-BR message, dialog open, typed values kept, nothing saved."""
    before = _people_rows(session_factory)
    dialog = PersonFormDialog(vm, None, None)
    _fill(dialog, name, gross, deductions)
    dialog.on_accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert dialog.error_label.text().strip() != ""
    assert dialog.name_edit.text() == name
    assert dialog.gross_salary_edit.text() == gross
    assert dialog.deductions_edit.text() == deductions
    assert _people_rows(session_factory) == before


def test_valid_create_persists_and_accepts(
    qt_app: object, session_factory: SessionFactory, vm: PersonManagementViewModel
) -> None:
    """Req 5.10: a valid OK saves the person and closes the dialog."""
    before = _people_rows(session_factory)
    dialog = PersonFormDialog(vm, None, None)
    _fill(dialog, "Ana", gross="1.000,00", deductions="100,00")
    dialog.on_accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert _people_rows(session_factory) == sorted(
        [*before, ("Ana", 1, 0, 100_000, 10_000)]
    )


def test_both_roles_can_be_saved_together(
    qt_app: object, session_factory: SessionFactory, vm: PersonManagementViewModel
) -> None:
    dialog = PersonFormDialog(vm, None, None)
    _fill(dialog, "Esposa")
    dialog.debtor_check.setChecked(True)
    dialog.on_accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert ("Esposa", 1, 1, 0, 0) in _people_rows(session_factory)


def test_saving_without_any_role_shows_error_and_saves_nothing(
    qt_app: object, session_factory: SessionFactory, vm: PersonManagementViewModel
) -> None:
    before = _people_rows(session_factory)
    dialog = PersonFormDialog(vm, None, None)
    _fill(dialog, "Sem Papel")
    dialog.owner_check.setChecked(False)
    dialog.on_accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert "Membro" in dialog.error_label.text()
    assert "Devedor" in dialog.error_label.text()
    assert _people_rows(session_factory) == before


def test_valid_edit_updates_same_record(
    qt_app: object, session_factory: SessionFactory, vm: PersonManagementViewModel
) -> None:
    """Req 5.10: editing then OK updates the person without creating another."""
    person_id = _seed_person(session_factory)
    count = len(_people_rows(session_factory))
    dialog = PersonFormDialog(vm, person_id, None)
    dialog.name_edit.setText("Sueli Silva")
    dialog.on_accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    rows = _people_rows(session_factory)
    assert len(rows) == count
    assert "Sueli Silva" in [r[0] for r in rows]


def test_persistence_failure_keeps_dialog_open_and_values(
    qt_app: object,
    session_factory: SessionFactory,
    vm: PersonManagementViewModel,
    fail_on_person_insert: None,
) -> None:
    """Req 5.11: trigger-induced failure -> 'falha ao salvar', values preserved."""
    before = _people_rows(session_factory)
    dialog = PersonFormDialog(vm, None, None)
    _fill(dialog, "Ana", gross="1.000,00", deductions="100,00")
    dialog.on_accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert "salvar" in dialog.error_label.text().lower()
    assert dialog.name_edit.text() == "Ana"
    assert dialog.gross_salary_edit.text() == "1.000,00"
    assert dialog.deductions_edit.text() == "100,00"
    assert _people_rows(session_factory) == before
