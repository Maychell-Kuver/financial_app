"""Household budget for a month: family net salary and Vale recharge amounts.

Read-only helpers over the repositories, used by the report to know how much
could be spent. Money is integer centavos.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from core.domain import Person
from core.services.recharge_terms import current_term

from db.repositories import (
    PersonRepository,
    RechargeTermRepository,
    VoucherCardRepository,
)
from ui.viewmodels.voucher_sources import net_salary_with_vouchers, whole_centavos


def salary_total_cents(session: Session, year: int, month: int) -> int:
    """Sum the net salary of every active person who can own expenses.

    Net comes from ``calculate_pay`` (gross minus deductions, tithe and
    offering) minus the tithe/offering of the person's Vales, whose recharge
    is the one in force in (year, month). Floored to whole centavos.

    Example:
        >>> salary_total_cents(session, 2026, 12)  # one member, gross R$ 1.000,00
        100000
    """
    owners = PersonRepository(session).list_active_owners()
    return sum(_net_cents(session, owner, year, month) for owner in owners)


def _net_cents(session: Session, person: Person, year: int, month: int) -> int:
    """Net salary of one person (Vale tithe/offering included) in whole centavos."""
    return whole_centavos(net_salary_with_vouchers(session, person, year, month))


@dataclass(frozen=True)
class VoucherBudget:
    """One Vale's recharge in force in a month (centavos; 0 before its first term)."""

    nickname: str
    payment_method_id: int
    total_cents: int


def voucher_budgets(session: Session, year: int, month: int) -> list[VoucherBudget]:
    """Return every Vale (ordered by id) with the recharge in force in (year, month).

    A Vale whose first term starts after the month counts 0.

    Example:
        >>> voucher_budgets(session, 2026, 12)
        [VoucherBudget(nickname='Alelo', payment_method_id=4, total_cents=80000)]
    """
    terms = RechargeTermRepository(session)
    budgets: list[VoucherBudget] = []
    for voucher in VoucherCardRepository(session).list_all():
        term = current_term(terms.list_for_voucher(voucher.id), year, month)
        amount = term.amount_centavos if term is not None else 0
        budgets.append(VoucherBudget(voucher.nickname, voucher.payment_method_id, amount))
    return budgets


def voucher_total_cents(session: Session, year: int, month: int) -> int:
    """Sum, over every Vale, the recharge amount in force in (year, month).

    A Vale whose first term starts after the month counts 0.

    Example:
        >>> voucher_total_cents(session, 2026, 12)
        80000
    """
    return sum(budget.total_cents for budget in voucher_budgets(session, year, month))


def voucher_payment_method_ids(session: Session) -> frozenset[int]:
    """Return the payment method id of every Vale (spending paid with it)."""
    vouchers = VoucherCardRepository(session).list_all()
    return frozenset(voucher.payment_method_id for voucher in vouchers)
