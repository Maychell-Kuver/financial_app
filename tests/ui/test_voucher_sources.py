"""voucher_sources: Vale recharges of one person for a month, as pay inputs."""

from decimal import Decimal

from sqlalchemy.orm import Session, sessionmaker

from core.domain import Person
from core.services.person_pay import PersonPay
from core.services.voucher_pay import VoucherPayInput
from db.repositories import PersonRepository
from tests.ui.person_support import seed_person
from tests.ui.voucher_support import seed_voucher
from ui.viewmodels.voucher_sources import (
    net_salary_with_vouchers,
    owner_voucher_inputs,
    pay_with_vouchers,
)


def _inputs(
    session_factory: sessionmaker[Session], person_id: int, year: int, month: int
) -> list[VoucherPayInput]:
    session = session_factory()
    try:
        return owner_voucher_inputs(session, person_id, year, month)
    finally:
        session.close()


def test_returns_recharge_term_in_force_for_the_month(
    session_factory: sessionmaker[Session],
) -> None:
    owner = seed_person(session_factory, "Alice")
    seed_voucher(
        session_factory,
        "Swile - Alimentação",
        owner,
        terms=((2033, 1, 50_000, 5), (2033, 6, 90_000, 5)),
        consider_in_tithe=True,
        consider_in_offering=True,
    )

    assert _inputs(session_factory, owner, 2033, 3) == [
        VoucherPayInput("Swile - Alimentação", 50_000, True, True)
    ]
    assert _inputs(session_factory, owner, 2033, 6) == [
        VoucherPayInput("Swile - Alimentação", 90_000, True, True)
    ]


def test_keeps_the_flags_of_each_vale(session_factory: sessionmaker[Session]) -> None:
    owner = seed_person(session_factory, "Alice")
    seed_voucher(session_factory, "Alelo", owner, terms=((2033, 1, 10_000, 5),))
    seed_voucher(
        session_factory,
        "Sodexo",
        owner,
        terms=((2033, 1, 20_000, 5),),
        consider_in_offering=True,
    )

    assert _inputs(session_factory, owner, 2033, 4) == [
        VoucherPayInput("Alelo", 10_000, False, False),
        VoucherPayInput("Sodexo", 20_000, False, True),
    ]


def test_vale_without_a_term_started_yet_is_skipped(
    session_factory: sessionmaker[Session],
) -> None:
    owner = seed_person(session_factory, "Alice")
    seed_voucher(session_factory, "Alelo", owner, terms=((2033, 6, 10_000, 5),))

    assert _inputs(session_factory, owner, 2033, 5) == []


def test_only_vales_of_the_given_owner_are_returned(
    session_factory: sessionmaker[Session],
) -> None:
    alice = seed_person(session_factory, "Alice")
    bob = seed_person(session_factory, "Bob")
    seed_voucher(session_factory, "Da Alice", alice, terms=((2033, 1, 10_000, 5),))
    seed_voucher(session_factory, "Do Bob", bob, terms=((2033, 1, 20_000, 5),))

    labels = [item.label for item in _inputs(session_factory, bob, 2033, 4)]

    assert labels == ["Do Bob"]


# --- pay_with_vouchers: salary + Vale tithe/offering in one PersonPay -------


def _person(
    session_factory: sessionmaker[Session],
    is_tither: bool = True,
    is_offerer: bool = True,
) -> Person:
    person_id = seed_person(
        session_factory,
        "Sueli",
        gross_salary=500_000,
        salary_deductions=50_000,
        is_tither=is_tither,
        is_offerer=is_offerer,
        offering_percent=10,
    )
    session = session_factory()
    try:
        person = PersonRepository(session).get_person(person_id)
    finally:
        session.close()
    assert person is not None
    return person


def _pay(session_factory: sessionmaker[Session], person: Person, month: int = 4) -> PersonPay:
    session = session_factory()
    try:
        return pay_with_vouchers(session, person, 2033, month)
    finally:
        session.close()


def _swile(session_factory: sessionmaker[Session], person: Person, **flags: bool) -> None:
    assert person.id is not None
    seed_voucher(
        session_factory, "Swile", person.id, terms=((2033, 1, 100_000, 5),), **flags
    )


def test_pay_without_vales_is_the_salary_pay(session_factory: sessionmaker[Session]) -> None:
    person = _person(session_factory)

    assert _pay(session_factory, person) == PersonPay(
        Decimal("50000"), Decimal("45000"), Decimal("355000")
    )


def test_pay_adds_vale_tithe_and_offering_to_the_salary_ones(
    session_factory: sessionmaker[Session],
) -> None:
    person = _person(session_factory)
    _swile(session_factory, person, consider_in_tithe=True, consider_in_offering=True)

    # Vale R$ 1.000,00: dízimo R$ 100,00; oferta 10% de R$ 900,00 = R$ 90,00.
    assert _pay(session_factory, person) == PersonPay(
        Decimal("60000"), Decimal("54000"), Decimal("336000")
    )


def test_pay_ignores_a_vale_without_marks(session_factory: sessionmaker[Session]) -> None:
    person = _person(session_factory)
    _swile(session_factory, person)

    assert _pay(session_factory, person).tithe == Decimal("50000")


def test_pay_skips_a_vale_that_has_no_term_yet(
    session_factory: sessionmaker[Session],
) -> None:
    person = _person(session_factory)
    assert person.id is not None
    seed_voucher(
        session_factory, "Swile", person.id, terms=((2033, 6, 100_000, 5),),
        consider_in_tithe=True,
    )

    assert _pay(session_factory, person, month=5).tithe == Decimal("50000")


def test_pay_ignores_vale_tithe_for_someone_who_is_not_a_tither(
    session_factory: sessionmaker[Session],
) -> None:
    person = _person(session_factory, is_tither=False)
    _swile(session_factory, person, consider_in_tithe=True)

    assert _pay(session_factory, person).tithe == Decimal("0")


def test_net_salary_with_vouchers_matches_the_pay_net(
    session_factory: sessionmaker[Session],
) -> None:
    person = _person(session_factory)
    _swile(session_factory, person, consider_in_tithe=True, consider_in_offering=True)
    session = session_factory()
    try:
        net = net_salary_with_vouchers(session, person, 2033, 4)
    finally:
        session.close()

    assert net == _pay(session_factory, person).net_salary
