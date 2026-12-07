"""PersonManagementViewModel: tithe/offering from Vales reduce the net salary."""

from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker

from core.services.voucher_pay import VoucherPayInput
from tests.ui.person_support import seed_person
from tests.ui.voucher_support import seed_voucher
from ui.viewmodels.person_management import PersonManagementViewModel

SessionFactory = sessionmaker[Session]
TERMS = ((2033, 1, 100_000, 5),)


@pytest.fixture
def vm(session_factory: SessionFactory) -> PersonManagementViewModel:
    return PersonManagementViewModel(session_factory, today=lambda: date(2033, 4, 15))


def _seed_tither(session_factory: SessionFactory) -> int:
    return seed_person(
        session_factory,
        "Sueli",
        gross_salary=500_000,
        salary_deductions=50_000,
        is_tither=True,
        is_offerer=True,
        offering_percent=10,
    )


def _net_text(vm: PersonManagementViewModel, person_id: int) -> str:
    return next(row for row in vm.list_rows() if row.id == person_id).net_salary_text


def test_row_net_without_vales_is_unchanged(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = _seed_tither(session_factory)

    assert _net_text(vm, person_id) == "R$ 3.550,00"


def test_row_net_subtracts_tithe_and_offering_of_the_vale(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = _seed_tither(session_factory)
    seed_voucher(
        session_factory,
        "Swile - Alimentação",
        person_id,
        terms=TERMS,
        consider_in_tithe=True,
        consider_in_offering=True,
    )

    # Recarga R$ 1.000,00: dízimo R$ 100,00 + oferta 10% de R$ 900,00 = R$ 90,00.
    assert _net_text(vm, person_id) == "R$ 3.360,00"


def test_row_net_ignores_vale_not_flagged(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = _seed_tither(session_factory)
    seed_voucher(session_factory, "Alelo", person_id, terms=TERMS)

    assert _net_text(vm, person_id) == "R$ 3.550,00"


def test_row_net_uses_the_month_given_by_the_clock(
    session_factory: SessionFactory,
) -> None:
    person_id = _seed_tither(session_factory)
    seed_voucher(
        session_factory, "Alelo", person_id, terms=((2033, 6, 100_000, 5),),
        consider_in_tithe=True,
    )
    before = PersonManagementViewModel(session_factory, today=lambda: date(2033, 5, 1))
    after = PersonManagementViewModel(session_factory, today=lambda: date(2033, 6, 1))

    assert _net_text(before, person_id) == "R$ 3.550,00"
    assert _net_text(after, person_id) == "R$ 3.450,00"


def test_list_voucher_sources_returns_the_vales_of_the_person(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = _seed_tither(session_factory)
    seed_voucher(
        session_factory, "Swile - Alimentação", person_id, terms=TERMS,
        consider_in_tithe=True,
    )

    assert vm.list_voucher_sources(person_id) == [
        VoucherPayInput("Swile - Alimentação", 100_000, True, False)
    ]


def test_list_voucher_sources_is_empty_for_a_person_without_vales(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = _seed_tither(session_factory)

    assert vm.list_voucher_sources(person_id) == []
