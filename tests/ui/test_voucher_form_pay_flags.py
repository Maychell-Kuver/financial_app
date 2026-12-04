"""VoucherFormDialog "Considerar no dízimo / na oferta" checkboxes (offscreen Qt).

Each checkbox is visible only when the selected owner holds the matching role.
New Vales start with the visible boxes checked; editing shows the saved choice.
The checkboxes live outside the QFormLayout so its label rows stay unchanged.
"""

import os
from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from tests.ui.voucher_support import reset_voucher_tables, seed_voucher
from ui.dto import VoucherRow
from ui.viewmodels.voucher_management import VoucherManagementViewModel
from ui.windows.voucher_form_dialog import VoucherFormDialog

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SessionFactory = sessionmaker[Session]
TODAY = date(2026, 12, 15)


@pytest.fixture
def vm(session_factory: SessionFactory) -> VoucherManagementViewModel:
    reset_voucher_tables(session_factory)
    return VoucherManagementViewModel(session_factory, today=lambda: TODAY)


def _person(session_factory: SessionFactory, name: str, tither: bool, offerer: bool) -> int:
    return seed_person(session_factory, name, is_tither=tither, is_offerer=offerer,
                       offering_percent=5 if offerer else 0)


def _shown(dialog: VoucherFormDialog) -> tuple[bool, bool]:
    return (not dialog.consider_tithe_check.isHidden(),
            not dialog.consider_offering_check.isHidden())


def _select(dialog: VoucherFormDialog, owner_id: int) -> None:
    dialog.owner_combo.setCurrentIndex(dialog.owner_combo.findData(owner_id))


def test_checkbox_labels(qt_app: object, vm: VoucherManagementViewModel,
                         session_factory: SessionFactory) -> None:
    _person(session_factory, "Ana", True, True)

    dialog = VoucherFormDialog(vm, None)

    assert dialog.consider_tithe_check.text() == "Considerar no dízimo"
    assert dialog.consider_offering_check.text() == "Considerar na oferta"


@pytest.mark.parametrize(
    ("tither", "offerer", "expected"),
    [(True, True, (True, True)), (True, False, (True, False)),
     (False, True, (False, True)), (False, False, (False, False))],
)
def test_visibility_follows_the_owner_roles(
    qt_app: object, vm: VoucherManagementViewModel, session_factory: SessionFactory,
    tither: bool, offerer: bool, expected: tuple[bool, bool],
) -> None:
    _person(session_factory, "Ana", tither, offerer)

    dialog = VoucherFormDialog(vm, None)

    assert _shown(dialog) == expected


def test_changing_the_owner_updates_the_visibility(
    qt_app: object, vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    both = _person(session_factory, "Ambos", True, True)
    plain = _person(session_factory, "Comum", False, False)
    dialog = VoucherFormDialog(vm, None)

    _select(dialog, both)
    assert _shown(dialog) == (True, True)
    _select(dialog, plain)
    assert _shown(dialog) == (False, False)


def test_new_vale_starts_with_the_visible_boxes_checked(
    qt_app: object, vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    _person(session_factory, "Ana", True, True)

    dialog = VoucherFormDialog(vm, None)

    assert dialog.consider_tithe_check.isChecked()
    assert dialog.consider_offering_check.isChecked()


def test_submit_sends_the_checked_state(
    qt_app: object, vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _person(session_factory, "Ana", True, True)
    dialog = VoucherFormDialog(vm, None)
    dialog.nickname_edit.setText("Alelo")
    dialog.amount_edit.setText("800,00")
    dialog.recharge_day_edit.setText("5")
    dialog.consider_tithe_check.setChecked(False)

    dialog.on_accept()

    row = next(r for r in vm.list_vouchers() if r.owner_id == owner)
    assert (row.consider_in_tithe, row.consider_in_offering) == (False, True)


def test_hidden_box_is_not_sent_as_checked(
    qt_app: object, vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _person(session_factory, "Ana", True, False)
    dialog = VoucherFormDialog(vm, None)
    dialog.nickname_edit.setText("Alelo")
    dialog.amount_edit.setText("800,00")
    dialog.recharge_day_edit.setText("5")

    dialog.on_accept()

    row = next(r for r in vm.list_vouchers() if r.owner_id == owner)
    assert (row.consider_in_tithe, row.consider_in_offering) == (True, False)


def test_edit_shows_the_saved_choice(
    qt_app: object, vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = _person(session_factory, "Ana", True, True)
    seed_voucher(session_factory, "Alelo", owner, consider_in_tithe=True)
    row: VoucherRow = vm.list_vouchers()[0]

    dialog = VoucherFormDialog(vm, row)

    assert _shown(dialog) == (True, True)
    assert dialog.consider_tithe_check.isChecked() is True
    assert dialog.consider_offering_check.isChecked() is False


def test_edit_with_an_inactive_owner_shows_no_checkbox(
    qt_app: object, vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = seed_person(session_factory, "Ex", is_tither=True, active=False)
    seed_voucher(session_factory, "Alelo", owner, consider_in_tithe=True)
    row: VoucherRow = vm.list_vouchers()[0]

    dialog = VoucherFormDialog(vm, row)

    assert _shown(dialog) == (False, False)
