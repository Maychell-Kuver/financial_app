"""PersonFormDialog: tithe/offering coming from Vales, shown before the net salary.

Contract: ``vouchers_label`` (QLabel) lists one block per Vale
("<nickname>", "Dízimo: R$ x", "Oferta: R$ y"), only the applicable lines, and is
hidden when there is none. ``net_salary_label`` already discounts those values.
"""

import os
from datetime import date

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from tests.ui.voucher_support import seed_voucher
from ui.viewmodels.person_management import PersonManagementViewModel
from ui.windows.person_form_dialog import PersonFormDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SessionFactory = sessionmaker[Session]
TERMS = ((2033, 1, 100_000, 5),)
SWILE_BLOCK = "Swile - Alimentação\nDízimo: R$ 100,00\nOferta: R$ 90,00"


def _settle() -> None:
    QTest.qWait(250)
    QCoreApplication.processEvents()


@pytest.fixture
def vm(session_factory: SessionFactory) -> PersonManagementViewModel:
    return PersonManagementViewModel(session_factory, today=lambda: date(2033, 4, 15))


def _seed_owner(session_factory: SessionFactory) -> int:
    return seed_person(
        session_factory,
        "Sueli",
        gross_salary=500_000,
        salary_deductions=50_000,
        is_tither=True,
        is_offerer=True,
        offering_percent=10,
    )


def _seed_swile(session_factory: SessionFactory, owner: int) -> None:
    seed_voucher(
        session_factory,
        "Swile - Alimentação",
        owner,
        terms=TERMS,
        consider_in_tithe=True,
        consider_in_offering=True,
    )


def test_section_lists_the_vale_with_tithe_and_offering(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _seed_owner(session_factory)
    _seed_swile(session_factory, owner)

    dialog = PersonFormDialog(vm, owner, None)

    assert not dialog.vouchers_label.isHidden()
    assert dialog.vouchers_label.text() == SWILE_BLOCK


def test_net_salary_discounts_the_vale_values(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _seed_owner(session_factory)
    _seed_swile(session_factory, owner)

    dialog = PersonFormDialog(vm, owner, None)

    assert dialog.net_salary_label.text() == "R$ 3.360,00"


def test_section_is_hidden_without_vales(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _seed_owner(session_factory)

    dialog = PersonFormDialog(vm, owner, None)

    assert dialog.vouchers_label.isHidden()
    assert dialog.net_salary_label.text() == "R$ 3.550,00"


def test_section_is_hidden_in_create_mode(
    qt_app: object, vm: PersonManagementViewModel
) -> None:
    dialog = PersonFormDialog(vm, None, None)

    assert dialog.vouchers_label.isHidden()


def test_unchecking_tither_drops_the_tithe_line_live(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _seed_owner(session_factory)
    _seed_swile(session_factory, owner)
    dialog = PersonFormDialog(vm, owner, None)

    dialog.tither_check.setChecked(False)
    _settle()

    # Sem dízimo, a oferta de 10% incide sobre a recarga inteira (R$ 100,00).
    assert dialog.vouchers_label.text() == "Swile - Alimentação\nOferta: R$ 100,00"


def test_unchecking_both_roles_hides_the_section(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _seed_owner(session_factory)
    _seed_swile(session_factory, owner)
    dialog = PersonFormDialog(vm, owner, None)

    dialog.tither_check.setChecked(False)
    dialog.offerer_check.setChecked(False)
    _settle()

    assert dialog.vouchers_label.isHidden()


def test_changing_the_offering_percent_updates_the_section(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _seed_owner(session_factory)
    _seed_swile(session_factory, owner)
    dialog = PersonFormDialog(vm, owner, None)

    dialog.offering_percent_edit.setText("5")
    _settle()

    assert dialog.vouchers_label.text() == (
        "Swile - Alimentação\nDízimo: R$ 100,00\nOferta: R$ 45,00"
    )
