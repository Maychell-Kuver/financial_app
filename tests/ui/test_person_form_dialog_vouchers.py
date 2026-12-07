"""PersonFormDialog: tithe/offering coming from Vales, shown before the net salary.

Contract: ``vouchers_label`` (QLabel) lists one block per Vale of the person with
a recharge in force ("<nickname>: R$ recarga", then "Dízimo: R$ x" and
"Oferta: R$ y" only when they apply), even for someone who is neither a tither
nor an offerer. It is hidden only when the person has no such Vale.
``net_salary_label`` discounts the Vale tithe/offering and adds the recharge.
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
SWILE_HEADER = "Swile - Alimentação: R$ 1.000,00"
SWILE_BLOCK = f"{SWILE_HEADER}\nDízimo: R$ 100,00\nOferta: R$ 90,00"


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

    # Contrato novo: R$ 3.550,00 − R$ 190,00 (dízimo/oferta) + R$ 1.000,00 (recarga).
    assert dialog.net_salary_label.text() == "R$ 4.360,00"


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
    assert dialog.vouchers_label.text() == f"{SWILE_HEADER}\nOferta: R$ 100,00"


def test_unchecking_both_roles_keeps_the_vale_and_its_amount(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    """Contrato novo (pedido do usuário): o vale continua visível, só com o valor."""
    owner = _seed_owner(session_factory)
    _seed_swile(session_factory, owner)
    dialog = PersonFormDialog(vm, owner, None)

    dialog.tither_check.setChecked(False)
    dialog.offerer_check.setChecked(False)
    _settle()

    assert not dialog.vouchers_label.isHidden()
    assert dialog.vouchers_label.text() == SWILE_HEADER
    # R$ 5.000,00 − R$ 500,00 + R$ 1.000,00.
    assert dialog.net_salary_label.text() == "R$ 5.500,00"


def test_vale_not_flagged_shows_only_its_amount(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _seed_owner(session_factory)
    seed_voucher(session_factory, "Alelo", owner, terms=((2033, 1, 30_000, 5),))

    dialog = PersonFormDialog(vm, owner, None)

    assert dialog.vouchers_label.text() == "Alelo: R$ 300,00"
    assert dialog.net_salary_label.text() == "R$ 3.850,00"


def test_every_vale_gets_its_own_block(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _seed_owner(session_factory)
    _seed_swile(session_factory, owner)
    seed_voucher(session_factory, "Alelo", owner, terms=((2033, 1, 30_000, 5),))

    dialog = PersonFormDialog(vm, owner, None)

    assert dialog.vouchers_label.text() == f"{SWILE_BLOCK}\n\nAlelo: R$ 300,00"


def test_vale_without_recharge_this_month_is_hidden(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _seed_owner(session_factory)
    seed_voucher(session_factory, "Alelo", owner, terms=((2033, 6, 30_000, 5),))

    dialog = PersonFormDialog(vm, owner, None)

    assert dialog.vouchers_label.isHidden()
    assert dialog.net_salary_label.text() == "R$ 3.550,00"


def test_changing_the_offering_percent_updates_the_section(
    qt_app: object, vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _seed_owner(session_factory)
    _seed_swile(session_factory, owner)
    dialog = PersonFormDialog(vm, owner, None)

    dialog.offering_percent_edit.setText("5")
    _settle()

    assert dialog.vouchers_label.text() == (
        f"{SWILE_HEADER}\nDízimo: R$ 100,00\nOferta: R$ 45,00"
    )
