"""Household budget for a month: family net salary and Vale recharge amounts.

Read-only helpers over the repositories, used by the report to know how much
could be spent. Money is integer centavos.
"""

from decimal import ROUND_FLOOR

from sqlalchemy.orm import Session

from core.domain import Person
from core.services.person_pay import calculate_pay
from core.services.recharge_terms import current_term

from db.repositories import (
    PersonRepository,
    RechargeTermRepository,
    VoucherCardRepository,
)


def salary_total_cents(session: Session) -> int:
    """Sum the net salary of every active person who can own expenses.

    Net comes from ``calculate_pay`` (gross minus deductions, tithe and
    offering), floored to whole centavos.

    Example:
        >>> salary_total_cents(session)  # one member, gross R$ 1.000,00
        100000
    """
    owners = PersonRepository(session).list_active_owners()
    return sum(_net_cents(owner) for owner in owners)


def _net_cents(person: Person) -> int:
    """Net salary of one person as whole centavos."""
    pay = calculate_pay(
        person.gross_salary,
        person.salary_deductions,
        person.is_tither,
        person.is_offerer,
        person.offering_percent,
    )
    return int(pay.net_salary.to_integral_value(rounding=ROUND_FLOOR))


def voucher_total_cents(session: Session, year: int, month: int) -> int:
    """Sum, over every Vale, the recharge amount in force in (year, month).

    A Vale whose first term starts after the month counts 0.

    Example:
        >>> voucher_total_cents(session, 2026, 12)
        80000
    """
    terms = RechargeTermRepository(session)
    total = 0
    for voucher in VoucherCardRepository(session).list_all():
        term = current_term(terms.list_for_voucher(voucher.id), year, month)
        total += term.amount_centavos if term is not None else 0
    return total


def voucher_payment_method_ids(session: Session) -> frozenset[int]:
    """Return the payment method id of every Vale (spending paid with it)."""
    vouchers = VoucherCardRepository(session).list_all()
    return frozenset(voucher.payment_method_id for voucher in vouchers)
