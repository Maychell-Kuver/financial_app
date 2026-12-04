"""Vale "consider in tithe/offering" flags through VoucherManagementViewModel.

The flags are saved as asked only when the owner holds the matching role
(tither / offerer); otherwise they are stored False, even if the caller sent
True (a hidden checkbox must never leave a meaningless "yes" in the database).
"""

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from tests.ui.voucher_support import reset_voucher_tables, seed_voucher
from ui.dto import VoucherFormValues
from ui.viewmodels.voucher_management import VoucherManagementViewModel

SessionFactory = sessionmaker[Session]
TODAY = date(2026, 12, 15)


def _form(owner_id: int, tithe: bool, offering: bool, nickname: str = "Alelo") -> VoucherFormValues:
    return VoucherFormValues(
        nickname, owner_id, "800,00", "5", "12/2026",
        consider_in_tithe=tithe, consider_in_offering=offering,
    )


@pytest.fixture
def vm(session_factory: SessionFactory) -> VoucherManagementViewModel:
    reset_voucher_tables(session_factory)
    return VoucherManagementViewModel(session_factory, today=lambda: TODAY)


def _flags(vm: VoucherManagementViewModel, nickname: str = "Alelo") -> tuple[bool, bool]:
    row = next(r for r in vm.list_vouchers() if r.nickname == nickname)
    return (row.consider_in_tithe, row.consider_in_offering)


def test_form_values_and_row_flags_default_to_false() -> None:
    form = VoucherFormValues("Alelo", 1, "800,00", "5", "12/2026")

    assert (form.consider_in_tithe, form.consider_in_offering) == (False, False)


@pytest.mark.parametrize(
    ("tither", "offerer", "expected"),
    [
        (True, True, (True, True)),
        (True, False, (True, False)),
        (False, True, (False, True)),
        (False, False, (False, False)),
    ],
)
def test_create_keeps_only_the_flags_the_owner_can_have(
    vm: VoucherManagementViewModel, session_factory: SessionFactory,
    tither: bool, offerer: bool, expected: tuple[bool, bool],
) -> None:
    owner = seed_person(session_factory, "Sueli", is_tither=tither, is_offerer=offerer,
                        offering_percent=5 if offerer else 0)

    result = vm.create(_form(owner, True, True))

    assert result.ok is True
    assert _flags(vm) == expected


def test_create_saves_false_when_the_user_unchecks_a_visible_flag(
    vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = seed_person(session_factory, "Sueli", is_tither=True, is_offerer=True,
                        offering_percent=5)

    vm.create(_form(owner, False, True))

    assert _flags(vm) == (False, True)


def test_update_changing_to_a_non_tither_owner_clears_the_tithe_flag(
    vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    tither = seed_person(session_factory, "Dizimista", is_tither=True)
    plain = seed_person(session_factory, "Comum")
    voucher = seed_voucher(session_factory, "Alelo", tither, consider_in_tithe=True)

    result = vm.update(voucher.id, _form(plain, True, True), "correct_current")

    assert result.ok is True
    assert _flags(vm) == (False, False)


def test_update_changes_the_flags_for_a_role_holding_owner(
    vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = seed_person(session_factory, "Sueli", is_tither=True, is_offerer=True,
                        offering_percent=5)
    voucher = seed_voucher(session_factory, "Alelo", owner, consider_in_tithe=True)

    vm.update(voucher.id, _form(owner, False, True), "correct_current")

    assert _flags(vm) == (False, True)


def test_list_vouchers_exposes_the_stored_flags(
    vm: VoucherManagementViewModel, session_factory: SessionFactory
) -> None:
    owner = seed_person(session_factory, "Sueli", is_tither=True)
    seed_voucher(session_factory, "Alelo", owner, consider_in_tithe=True)

    assert _flags(vm) == (True, False)
