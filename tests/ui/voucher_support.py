"""Shared test helpers for the Vale (voucher card) suite (test code only).

Same role as ``card_support``/``person_support``. Snapshots use raw SQL so they
never depend on new ORM code; anything that needs production code added by this
feature (repositories, domain classes) is imported lazily inside the function,
so a missing implementation fails the test at call time (the right reason), not
at collection.

Stable API:
    reset_voucher_tables(session_factory)
    seed_voucher(session_factory, nickname, owner_id, terms=...) -> VoucherCard
    take_voucher_snapshot(session_factory) -> VoucherSnapshot
    seed_expense_for(...)  # re-exported from card_support
"""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from tests.ui.card_support import seed_expense_for
from ui.unit_of_work import unit_of_work

__all__ = [
    "DEFAULT_TERMS",
    "VoucherSnapshot",
    "reset_voucher_tables",
    "seed_expense_for",
    "seed_voucher",
    "take_voucher_snapshot",
]

SessionFactory = sessionmaker[Session]
Row = tuple[object, ...]

# (year, month, amount_centavos, recharge_day)
Term = tuple[int, int, int, int]
DEFAULT_TERMS: tuple[Term, ...] = ((2026, 12, 80_000, 5),)

_WIPE_ORDER = (
    "payment",
    "installment",
    "expense",
    "voucher_recharge_term",
    "voucher_card",
    "card",
    "payment_method",
    "person",
)


@dataclass(frozen=True)
class VoucherSnapshot:
    """Observable state used to prove the database was (not) changed."""

    payment_methods: list[Row]
    vouchers: list[Row]
    terms: list[Row]
    expense_count: int


def reset_voucher_tables(session_factory: SessionFactory) -> None:
    """Empty every table the voucher tests touch (setup, not an assertion)."""
    with unit_of_work(session_factory) as session:
        for table in _WIPE_ORDER:
            session.execute(text(f"DELETE FROM {table}"))  # noqa: S608


def _pay_flag_kwargs(tithe: bool, offering: bool) -> dict[str, bool]:
    """Only the flags set to True, so seeds without flags never touch the new fields."""
    flags = {"consider_in_tithe": tithe, "consider_in_offering": offering}
    return {name: value for name, value in flags.items() if value}


def seed_voucher(
    session_factory: SessionFactory,
    nickname: str,
    owner_id: int,
    terms: tuple[Term, ...] = DEFAULT_TERMS,
    consider_in_tithe: bool = False,
    consider_in_offering: bool = False,
):
    """Insert payment_method (type 'voucher') + voucher + terms; return the voucher.

    The two ``consider_*`` flags are stored as given (default False), so tests
    can seed a Vale that is already counted in the owner's tithe/offering.
    """
    from core.domain import RechargeTerm, VoucherCard
    from db.repositories import (
        PaymentMethodRepository,
        RechargeTermRepository,
        VoucherCardRepository,
    )

    with unit_of_work(session_factory) as session:
        method_id = PaymentMethodRepository(session).add(name=nickname, type="voucher")
        voucher = VoucherCardRepository(session).add(
            VoucherCard(
                payment_method_id=method_id,
                nickname=nickname,
                owner_person_id=owner_id,
                **_pay_flag_kwargs(consider_in_tithe, consider_in_offering),
            )
        )
        for year, month, amount, day in terms:
            RechargeTermRepository(session).upsert(
                RechargeTerm(voucher.id, year, month, amount, day)
            )
        return voucher


def _rows(session: Session, sql: str) -> list[Row]:
    return [tuple(row) for row in session.execute(text(sql))]


def take_voucher_snapshot(session_factory: SessionFactory) -> VoucherSnapshot:
    """Capture payment methods, vouchers, terms and the expense count."""
    with unit_of_work(session_factory) as session:
        return VoucherSnapshot(
            payment_methods=_rows(session, "SELECT * FROM payment_method ORDER BY id"),
            vouchers=_rows(session, "SELECT * FROM voucher_card ORDER BY id"),
            terms=_rows(session, "SELECT * FROM voucher_recharge_term ORDER BY id"),
            expense_count=session.execute(text("SELECT COUNT(*) FROM expense")).scalar_one(),
        )
