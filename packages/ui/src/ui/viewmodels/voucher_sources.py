"""Vale recharges of one person for a month, as inputs of the tithe/offering math.

Read-only helpers over the repositories (no Qt). Money is integer centavos.
"""

from dataclasses import replace
from decimal import ROUND_FLOOR, Decimal

from sqlalchemy.orm import Session

from core.domain import Person, VoucherCard
from core.services.person_pay import PersonPay, calculate_pay
from core.services.recharge_terms import current_term
from core.services.voucher_pay import (
    VoucherPayInput,
    net_after_vouchers,
    total_recharge,
    voucher_pay_lines,
)

from db.repositories import RechargeTermRepository, VoucherCardRepository


def owner_voucher_inputs(
    session: Session, person_id: int, year: int, month: int
) -> list[VoucherPayInput]:
    """Vales owned by ``person_id`` with the recharge in force in (year, month).

    A Vale whose first term starts after the month is left out (it counts 0).

    Example:
        >>> owner_voucher_inputs(session, 1, 2026, 12)
        [VoucherPayInput(label='Swile', recharge_centavos=10000, ...)]
    """
    terms = RechargeTermRepository(session)
    inputs: list[VoucherPayInput] = []
    for voucher in VoucherCardRepository(session).list_all():
        if voucher.owner_person_id != person_id:
            continue
        term = current_term(terms.list_for_voucher(voucher.id), year, month)
        if term is not None:
            inputs.append(_to_input(voucher, term.amount_centavos))
    return inputs


def _to_input(voucher: VoucherCard, recharge_centavos: int) -> VoucherPayInput:
    return VoucherPayInput(
        voucher.nickname,
        recharge_centavos,
        voucher.consider_in_tithe,
        voucher.consider_in_offering,
    )


def pay_with_vouchers(
    session: Session, person: Person, year: int, month: int
) -> PersonPay:
    """Tithe, offering and net of ``person``, salary and Vales together.

    Tithe and offering are the salary ones plus those of the Vales; the net is
    the salary net already minus the Vale values.

    Example:
        >>> pay_with_vouchers(session, person, 2026, 12).tithe
        Decimal('60000')
    """
    assert person.id is not None  # people read from the database always have an id
    return _pay_from(person, owner_voucher_inputs(session, person.id, year, month))


def pay_with_voucher_income(
    session: Session, person: Person, year: int, month: int
) -> PersonPay:
    """Like ``pay_with_vouchers``, but the net also adds the Vale recharges.

    This is what the person really receives (people list). The month report
    keeps ``pay_with_vouchers``: it counts the Vale as a separate budget.

    Example:
        >>> pay_with_voucher_income(session, person, 2026, 12).net_salary
        Decimal('436000')
    """
    assert person.id is not None  # people read from the database always have an id
    vouchers = owner_voucher_inputs(session, person.id, year, month)
    pay = _pay_from(person, vouchers)
    return replace(pay, net_salary=pay.net_salary + total_recharge(vouchers))


def _pay_from(person: Person, vouchers: list[VoucherPayInput]) -> PersonPay:
    """Salary pay plus the tithe/offering of ``vouchers`` (net discounts them)."""
    salary = calculate_pay(
        person.gross_salary,
        person.salary_deductions,
        person.is_tither,
        person.is_offerer,
        person.offering_percent,
    )
    lines = voucher_pay_lines(
        vouchers, person.is_tither, person.is_offerer, person.offering_percent
    )
    return PersonPay(
        salary.tithe + sum((line.tithe for line in lines), Decimal(0)),
        salary.offering + sum((line.offering for line in lines), Decimal(0)),
        net_after_vouchers(salary.net_salary, lines),
    )


def net_salary_with_vouchers(
    session: Session, person: Person, year: int, month: int
) -> Decimal:
    """Net salary of ``person`` minus the tithe/offering of their Vales.

    Example:
        >>> net_salary_with_vouchers(session, person, 2026, 12)
        Decimal('336000')
    """
    return pay_with_vouchers(session, person, year, month).net_salary


def whole_centavos(amount: Decimal) -> int:
    """Floor ``amount`` to whole centavos (the budget never overstates income)."""
    return int(amount.to_integral_value(rounding=ROUND_FLOOR))
