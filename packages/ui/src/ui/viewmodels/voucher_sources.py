"""Vale recharges of one person for a month, as inputs of the tithe/offering math.

Read-only helpers over the repositories (no Qt). Money is integer centavos.
"""

from decimal import ROUND_FLOOR, Decimal

from sqlalchemy.orm import Session

from core.domain import Person, VoucherCard
from core.services.person_pay import calculate_pay
from core.services.recharge_terms import current_term
from core.services.voucher_pay import (
    VoucherPayInput,
    net_after_vouchers,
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


def net_salary_with_vouchers(
    session: Session, person: Person, year: int, month: int
) -> Decimal:
    """Net salary of ``person`` minus the tithe/offering of their Vales.

    Example:
        >>> net_salary_with_vouchers(session, person, 2026, 12)
        Decimal('336000')
    """
    assert person.id is not None  # people read from the database always have an id
    net = calculate_pay(
        person.gross_salary,
        person.salary_deductions,
        person.is_tither,
        person.is_offerer,
        person.offering_percent,
    ).net_salary
    vouchers = owner_voucher_inputs(session, person.id, year, month)
    lines = voucher_pay_lines(
        vouchers, person.is_tither, person.is_offerer, person.offering_percent
    )
    return net_after_vouchers(net, lines)


def whole_centavos(amount: Decimal) -> int:
    """Floor ``amount`` to whole centavos (the budget never overstates income)."""
    return int(amount.to_integral_value(rounding=ROUND_FLOOR))
