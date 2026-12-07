"""voucher_sources: Vale recharges of one person for a month, as pay inputs."""

from sqlalchemy.orm import Session, sessionmaker

from core.services.voucher_pay import VoucherPayInput
from tests.ui.person_support import seed_person
from tests.ui.voucher_support import seed_voucher
from ui.viewmodels.voucher_sources import owner_voucher_inputs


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
