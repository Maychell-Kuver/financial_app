"""Saving a recurring purchase links every month (and every rateio part).

Only recurring purchases get a ``recurrence_id``; single, installment and plain
rateio expenses keep it empty.
"""

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import ExpenseRepository

from tests.ui.delete_support import (
    RECURRING_MONTHS,
    expense_ids_by_month,
    save_recurring_boleto,
)
from tests.ui.edit_support import (  # noqa: F401  (refs is a fixture)
    create_expense,
    refs,
    stored_expense,
)
from tests.ui.rateio_support import (
    expenses_of,
    rateio_draft,
    save_rateio,
    seed_rateio_refs,
)
from ui.unit_of_work import unit_of_work

SessionFactory = sessionmaker[Session]


def _recurrence_ids(session_factory: SessionFactory) -> list[int | None]:
    ids = expense_ids_by_month(session_factory)
    with unit_of_work(session_factory) as session:
        repo = ExpenseRepository(session)
        return [repo.get(expense_id).recurrence_id for expense_id in ids]


def test_every_month_of_a_recurring_purchase_shares_one_recurrence_id(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    save_recurring_boleto(session_factory, refs, months=3)

    found = _recurrence_ids(session_factory)

    assert len(found) == len(RECURRING_MONTHS)
    assert None not in found
    assert len(set(found)) == 1


def test_two_recurring_purchases_get_different_recurrence_ids(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    save_recurring_boleto(session_factory, refs, months=3)
    save_recurring_boleto(session_factory, refs, months=3)

    found = _recurrence_ids(session_factory)

    assert len(found) == 6
    assert len(set(found)) == 2


def test_a_recurring_rateio_links_all_months_and_parts_but_keeps_groups_apart(
    session_factory: SessionFactory,
) -> None:
    refs = seed_rateio_refs(session_factory)
    draft = rateio_draft(refs, debtors=["richard"], method="boleto")
    draft.recurrence_months = 3
    save_rateio(session_factory, draft)

    parts = [p for y, m in [(2026, 12), (2027, 1), (2027, 2)]
             for p in expenses_of(session_factory, y, m)]

    assert len(parts) == 6
    assert len({p.recurrence_id for p in parts}) == 1 and parts[0].recurrence_id is not None
    assert len({p.group_id for p in parts}) == 3


def test_single_installment_and_plain_rateio_expenses_have_no_recurrence(
    session_factory: SessionFactory, refs: dict[str, int]
) -> None:
    single = create_expense(session_factory, refs, "boleto")
    plan = create_expense(session_factory, refs, "boleto", installments=3, total=30_000)

    assert stored_expense(session_factory, single).recurrence_id is None
    assert stored_expense(session_factory, plan).recurrence_id is None


def test_plain_rateio_has_no_recurrence(session_factory: SessionFactory) -> None:
    refs = seed_rateio_refs(session_factory)
    save_rateio(session_factory, rateio_draft(refs, debtors=["richard"], method="boleto"))

    assert {p.recurrence_id for p in expenses_of(session_factory)} == {None}
