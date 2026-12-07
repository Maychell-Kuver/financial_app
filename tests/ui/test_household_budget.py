"""household_budget: family net salary and Vale recharge available in a month."""

from sqlalchemy.orm import Session, sessionmaker

from tests.ui.person_support import seed_person
from tests.ui.voucher_support import seed_voucher

from ui.viewmodels.household_budget import (
    VoucherBudget,
    salary_total_cents,
    voucher_budgets,
    voucher_payment_method_ids,
    voucher_total_cents,
)


def _salary(
    session_factory: sessionmaker[Session], year: int = 2033, month: int = 4
) -> int:
    session = session_factory()
    try:
        return salary_total_cents(session, year, month)
    finally:
        session.close()


def _voucher_total(session_factory: sessionmaker[Session], year: int, month: int) -> int:
    session = session_factory()
    try:
        return voucher_total_cents(session, year, month)
    finally:
        session.close()


def _budgets(
    session_factory: sessionmaker[Session], year: int = 2033, month: int = 4
) -> list[VoucherBudget]:
    session = session_factory()
    try:
        return voucher_budgets(session, year, month)
    finally:
        session.close()


def _method_ids(session_factory: sessionmaker[Session]) -> frozenset[int]:
    session = session_factory()
    try:
        return voucher_payment_method_ids(session)
    finally:
        session.close()


def test_salary_is_zero_without_people(session_factory: sessionmaker[Session]) -> None:
    assert _salary(session_factory) == 0


def test_salary_sums_net_of_active_members(session_factory: sessionmaker[Session]) -> None:
    seed_person(session_factory, "Alice", gross_salary=150_000, salary_deductions=50_000)
    seed_person(session_factory, "Carol", gross_salary=200_000)

    assert _salary(session_factory) == 300_000


def test_salary_ignores_inactive_and_debtor_only_people(
    session_factory: sessionmaker[Session],
) -> None:
    seed_person(session_factory, "Alice", gross_salary=100_000)
    seed_person(session_factory, "Dave", gross_salary=999_999, active=False)
    seed_person(session_factory, "Erin", type="debtor", gross_salary=500_000)

    assert _salary(session_factory) == 100_000


def test_salary_discounts_tithe_and_offering(session_factory: sessionmaker[Session]) -> None:
    """Net comes from calculate_pay, so tithe/offering reduce the salary."""
    seed_person(
        session_factory,
        "Alice",
        gross_salary=500_000,
        salary_deductions=50_000,
        is_tither=True,
        is_offerer=True,
        offering_percent=10,
    )

    assert _salary(session_factory) == 355_000


def test_voucher_total_is_zero_without_vouchers(session_factory: sessionmaker[Session]) -> None:
    assert _voucher_total(session_factory, 2033, 4) == 0


def test_voucher_total_uses_term_in_force_for_the_month(
    session_factory: sessionmaker[Session],
) -> None:
    owner = seed_person(session_factory, "Alice")
    seed_voucher(
        session_factory,
        "Alelo",
        owner,
        terms=((2033, 1, 50_000, 5), (2033, 6, 90_000, 5)),
    )

    assert _voucher_total(session_factory, 2033, 3) == 50_000
    assert _voucher_total(session_factory, 2033, 6) == 90_000


def test_voucher_before_first_term_counts_zero(session_factory: sessionmaker[Session]) -> None:
    owner = seed_person(session_factory, "Alice")
    seed_voucher(session_factory, "Alelo", owner, terms=((2033, 1, 50_000, 5),))

    assert _voucher_total(session_factory, 2032, 12) == 0


def test_several_vouchers_are_summed(session_factory: sessionmaker[Session]) -> None:
    owner = seed_person(session_factory, "Alice")
    seed_voucher(session_factory, "Alelo", owner, terms=((2033, 1, 50_000, 5),))
    seed_voucher(session_factory, "Sodexo", owner, terms=((2033, 1, 30_000, 5),))

    assert _voucher_total(session_factory, 2033, 4) == 80_000


def test_voucher_payment_method_ids(session_factory: sessionmaker[Session]) -> None:
    owner = seed_person(session_factory, "Alice")
    first = seed_voucher(session_factory, "Alelo", owner, terms=((2033, 1, 50_000, 5),))
    second = seed_voucher(session_factory, "Sodexo", owner, terms=((2033, 1, 30_000, 5),))

    assert _method_ids(session_factory) == frozenset(
        {first.payment_method_id, second.payment_method_id}
    )


def test_voucher_payment_method_ids_empty(session_factory: sessionmaker[Session]) -> None:
    assert _method_ids(session_factory) == frozenset()


def _seed_tither_with_vale(session_factory: sessionmaker[Session]) -> int:
    owner = seed_person(
        session_factory,
        "Alice",
        gross_salary=500_000,
        salary_deductions=50_000,
        is_tither=True,
        is_offerer=True,
        offering_percent=10,
    )
    seed_voucher(
        session_factory,
        "Swile - Alimentação",
        owner,
        terms=((2033, 6, 100_000, 5),),
        consider_in_tithe=True,
        consider_in_offering=True,
    )
    return owner


def test_salary_discounts_tithe_and_offering_of_vales(
    session_factory: sessionmaker[Session],
) -> None:
    """Vale tithe R$ 100,00 + offering R$ 90,00 come off the R$ 3.550,00 net."""
    _seed_tither_with_vale(session_factory)

    assert _salary(session_factory, 2033, 6) == 336_000


def test_salary_ignores_vale_before_its_first_term(
    session_factory: sessionmaker[Session],
) -> None:
    _seed_tither_with_vale(session_factory)

    assert _salary(session_factory, 2033, 5) == 355_000


# --- voucher_budgets: one budget per Vale -----------------------------------


def test_voucher_budgets_is_empty_without_vouchers(
    session_factory: sessionmaker[Session],
) -> None:
    assert _budgets(session_factory) == []


def test_voucher_budgets_has_one_item_per_vale(
    session_factory: sessionmaker[Session],
) -> None:
    owner = seed_person(session_factory, "Alice")
    alelo = seed_voucher(session_factory, "Alelo", owner, terms=((2033, 1, 50_000, 5),))
    sodexo = seed_voucher(session_factory, "Sodexo", owner, terms=((2033, 1, 30_000, 5),))

    assert sorted(_budgets(session_factory), key=lambda b: b.nickname) == [
        VoucherBudget("Alelo", alelo.payment_method_id, 50_000),
        VoucherBudget("Sodexo", sodexo.payment_method_id, 30_000),
    ]


def test_voucher_budget_before_first_term_is_zero(
    session_factory: sessionmaker[Session],
) -> None:
    owner = seed_person(session_factory, "Alice")
    alelo = seed_voucher(session_factory, "Alelo", owner, terms=((2033, 6, 50_000, 5),))

    assert _budgets(session_factory, 2033, 5) == [
        VoucherBudget("Alelo", alelo.payment_method_id, 0)
    ]


def test_voucher_budgets_sum_matches_the_total(
    session_factory: sessionmaker[Session],
) -> None:
    owner = seed_person(session_factory, "Alice")
    seed_voucher(session_factory, "Alelo", owner, terms=((2033, 1, 50_000, 5),))
    seed_voucher(session_factory, "Sodexo", owner, terms=((2033, 1, 30_050, 5),))

    total = sum(budget.total_cents for budget in _budgets(session_factory))

    assert total == _voucher_total(session_factory, 2033, 4) == 80_050
