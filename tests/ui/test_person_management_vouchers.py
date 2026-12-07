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
    # Contrato novo (pedido do usuário): a recarga soma ao líquido.
    # R$ 3.550,00 − R$ 190,00 + R$ 1.000,00.
    assert _net_text(vm, person_id) == "R$ 4.360,00"


def test_row_net_ignores_vale_not_flagged(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = _seed_tither(session_factory)
    seed_voucher(session_factory, "Alelo", person_id, terms=TERMS)

    # Sem marcas não há dízimo/oferta do vale, mas a recarga soma ao líquido.
    assert _net_text(vm, person_id) == "R$ 4.550,00"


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
    # R$ 3.550,00 − dízimo R$ 100,00 + recarga R$ 1.000,00.
    assert _net_text(after, person_id) == "R$ 4.450,00"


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


# --- Total Dízimo / Total Oferta columns of the people list ----------------


def _row(vm: PersonManagementViewModel, person_id: int):  # noqa: ANN202
    return next(row for row in vm.list_rows() if row.id == person_id)


def test_row_totals_add_salary_and_vale_tithe_and_offering(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = _seed_tither(session_factory)
    seed_voucher(
        session_factory, "Swile - Alimentação", person_id, terms=TERMS,
        consider_in_tithe=True, consider_in_offering=True,
    )

    row = _row(vm, person_id)

    # Dízimo: R$ 500,00 do salário + R$ 100,00 do vale.
    assert row.tithe_total_text == "R$ 600,00"
    # Oferta: R$ 450,00 do salário + R$ 90,00 do vale.
    assert row.offering_total_text == "R$ 540,00"
    # R$ 3.360,00 + R$ 1.000,00 recebidos no vale.
    assert row.net_salary_text == "R$ 4.360,00"


def test_row_net_adds_the_vale_of_someone_who_is_not_tither_nor_offerer(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(session_factory, "Bia", gross_salary=500_000)
    seed_voucher(
        session_factory, "Alelo", person_id, terms=TERMS,
        consider_in_tithe=True, consider_in_offering=True,
    )

    assert _net_text(vm, person_id) == "R$ 6.000,00"


def test_row_totals_without_vales_are_the_salary_ones(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    row = _row(vm, _seed_tither(session_factory))

    assert (row.tithe_total_text, row.offering_total_text) == ("R$ 500,00", "R$ 450,00")


def test_row_shows_a_dash_for_who_is_not_tither_nor_offerer(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(session_factory, "Bia", gross_salary=500_000)

    row = _row(vm, person_id)

    assert (row.tithe_total_text, row.offering_total_text) == ("—", "—")


def test_row_dash_is_per_column(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(
        session_factory, "Caio", gross_salary=500_000, is_tither=True
    )

    row = _row(vm, person_id)

    assert (row.tithe_total_text, row.offering_total_text) == ("R$ 500,00", "—")


def test_row_shows_zero_for_a_tither_with_no_amount(
    vm: PersonManagementViewModel, session_factory: SessionFactory
) -> None:
    person_id = seed_person(
        session_factory, "Dani", is_tither=True, is_offerer=True, offering_percent=10
    )

    row = _row(vm, person_id)

    assert (row.tithe_total_text, row.offering_total_text) == ("R$ 0,00", "R$ 0,00")


def test_row_totals_follow_the_month_of_the_clock(
    session_factory: SessionFactory,
) -> None:
    person_id = _seed_tither(session_factory)
    seed_voucher(
        session_factory, "Alelo", person_id, terms=((2033, 6, 100_000, 5),),
        consider_in_tithe=True,
    )
    before = PersonManagementViewModel(session_factory, today=lambda: date(2033, 5, 1))
    after = PersonManagementViewModel(session_factory, today=lambda: date(2033, 6, 1))

    assert _row(before, person_id).tithe_total_text == "R$ 500,00"
    assert _row(after, person_id).tithe_total_text == "R$ 600,00"
