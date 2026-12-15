"""Creditor role in the people flow: validation, management, references, dialog.

A person can be a creditor (someone the user owes) next to the Membro and
Devedor roles, and carries a free-text ``payment_info`` ("Pix para CPF: ...").
"""

import os
from dataclasses import replace

import pytest
from PySide6.QtWidgets import QDialog, QPlainTextEdit
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import make_form_values, reset_person_tables
from ui.dto import PersonFormValues
from ui.unit_of_work import unit_of_work
from ui.viewmodels.person_management import PersonManagementViewModel
from ui.viewmodels.person_validation import validate_person_form
from ui.viewmodels.references import ReferenceDataViewModel
from ui.windows.person_form_dialog import PersonFormDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SessionFactory = sessionmaker[Session]
INFO = "Pix para CPF: 123.456.789-00"


def _creditor_values(name: str = "Matheus", **changes: object) -> PersonFormValues:
    base = make_form_values(name=name, can_own=False, can_be_debtor=False)
    fields: dict[str, object] = {"can_be_creditor": True, "payment_info": INFO, **changes}
    return replace(base, **fields)  # type: ignore[type-var]


# --- validation -----------------------------------------------------------


def test_creditor_only_form_is_valid_and_keeps_payment_info() -> None:
    person, errors = validate_person_form(_creditor_values(), [], None)

    assert errors == []
    assert person is not None
    assert person.can_be_creditor is True and person.payment_info == INFO
    assert (person.can_own, person.can_be_debtor) == (False, False)


def test_payment_info_is_trimmed() -> None:
    values = _creditor_values(payment_info="  Conta X  ")

    person, _ = validate_person_form(values, [], None)

    assert person is not None and person.payment_info == "Conta X"


def test_form_without_any_role_names_the_three_roles() -> None:
    values = replace(make_form_values(can_own=False, can_be_debtor=False), can_be_creditor=False)

    person, errors = validate_person_form(values, [], None)

    assert person is None
    assert [e.message for e in errors] == [
        "Selecione ao menos um papel: Membro, Devedor ou Credor."
    ]


def test_payment_info_longer_than_limit_is_rejected_naming_the_field() -> None:
    values = _creditor_values(payment_info="x" * 501)

    person, errors = validate_person_form(values, [], None)

    assert person is None
    assert [e.field for e in errors] == ["payment_info"]
    assert "501" in errors[0].message


# --- management viewmodel -------------------------------------------------


@pytest.fixture
def vm(session_factory: SessionFactory) -> PersonManagementViewModel:
    reset_person_tables(session_factory)
    return PersonManagementViewModel(session_factory)


def test_create_creditor_and_read_it_back(vm: PersonManagementViewModel) -> None:
    result = vm.create(_creditor_values())

    assert result.ok and result.person_id is not None
    values = vm.get_form_values(result.person_id)
    assert values.can_be_creditor is True and values.payment_info == INFO


def _debt_methods(session_factory: SessionFactory) -> list[tuple[str, str]]:
    from db.repositories import PaymentMethodRepository

    with unit_of_work(session_factory) as session:
        rows = PaymentMethodRepository(session).list_all()
    return [(name, kind) for _i, name, kind in rows if kind == "person_debt"]


def test_creating_a_creditor_registers_the_debt_payment_method_once(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    assert _debt_methods(session_factory) == []

    vm.create(_creditor_values("Matheus"))
    vm.create(_creditor_values("Ana"))

    assert _debt_methods(session_factory) == [("Dívida com pessoa", "person_debt")]


def test_creating_a_non_creditor_does_not_register_the_method(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    vm.create(make_form_values("Dono"))

    assert _debt_methods(session_factory) == []


def test_editing_a_person_into_a_creditor_registers_the_method(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = vm.create(make_form_values("Dono")).person_id

    vm.update(person_id, replace(make_form_values("Dono"), can_be_creditor=True))

    assert _debt_methods(session_factory) == [("Dívida com pessoa", "person_debt")]


@pytest.mark.parametrize(
    ("own", "debtor", "creditor", "label"),
    [
        (False, False, True, "Credor"),
        (True, False, True, "Membro e Credor"),
        (False, True, True, "Devedor e Credor"),
        (True, True, True, "Membro, Devedor e Credor"),
        (True, True, False, "Membro e Devedor"),
    ],
)
def test_role_label_includes_creditor(
    vm: PersonManagementViewModel, own: bool, debtor: bool, creditor: bool, label: str
) -> None:
    values = replace(
        make_form_values(can_own=own, can_be_debtor=debtor),
        can_be_creditor=creditor,
    )
    assert vm.create(values).ok

    assert vm.list_rows()[0].type_label == label


# --- references -----------------------------------------------------------


def test_references_creditors_lists_only_active_creditors(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    ana = vm.create(_creditor_values("Ana")).person_id
    vm.create(_creditor_values("Beto"))
    vm.create(make_form_values("Dono"))
    vm.deactivate(ana)

    with unit_of_work(session_factory) as session:
        names = [ref.name for ref in ReferenceDataViewModel(session).creditors()]

    assert names == ["Beto"]


# --- dialog ---------------------------------------------------------------


def test_dialog_has_creditor_check_and_payment_info_box(
    qt_app: object, vm: PersonManagementViewModel
) -> None:
    dialog = PersonFormDialog(vm, None, None)

    assert dialog.creditor_check.text() == "Credor (pode receber)"
    assert not dialog.creditor_check.isChecked()
    assert isinstance(dialog.payment_info_edit, QPlainTextEdit)
    assert dialog.payment_info_edit.toPlainText() == ""


def test_dialog_saves_creditor_with_multiline_payment_info(
    qt_app: object, vm: PersonManagementViewModel
) -> None:
    dialog = PersonFormDialog(vm, None, None)
    dialog.name_edit.setText("Matheus")
    dialog.owner_check.setChecked(False)
    dialog.creditor_check.setChecked(True)
    dialog.payment_info_edit.setPlainText("Pix: 123\nBanco X")

    dialog.on_accept()

    assert dialog.result() == QDialog.DialogCode.Accepted
    [row] = vm.list_rows()
    values = vm.get_form_values(row.id)
    assert values.can_be_creditor is True
    assert values.payment_info == "Pix: 123\nBanco X"


def test_dialog_prefills_creditor_fields_when_editing(
    qt_app: object, vm: PersonManagementViewModel
) -> None:
    person_id = vm.create(_creditor_values()).person_id

    dialog = PersonFormDialog(vm, person_id, None)

    assert dialog.creditor_check.isChecked()
    assert dialog.payment_info_edit.toPlainText() == INFO
