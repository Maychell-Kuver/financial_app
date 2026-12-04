"""Saving mid-plan stores the earlier installments too, already paid in full.

The payment date is ``purchase_date`` or, without it, the installment's own due
date. This is independent of ``is_auto_paid`` (a boleto is never auto-paid, yet
its earlier installments are history).
"""

from dataclasses import replace
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PaymentRepository,
)

from tests.ui.test_save_no_split import (
    _seed_prerequisites,
    _twelve_part_draft,
)
from tests.ui.test_save_split import (
    _in_progress_split_draft,
    _seed_split_prerequisites,
)
from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel

# (installment number, installment amount, total paid, payment dates)
Row = tuple[int, int, int, list[date]]


def _rows(session_factory: sessionmaker[Session], expense_id: int | None) -> list[Row]:
    with unit_of_work(session_factory) as session:
        payments = PaymentRepository(session)
        rows: list[Row] = []
        for inst in InstallmentRepository(session).list_by_expense(expense_id):
            found = payments.list_by_installment(inst.id)
            rows.append(
                (inst.number, inst.amount, sum(p.amount for p in found), [p.date for p in found])
            )
        return sorted(rows)


def test_pix_saves_every_installment_and_pays_previous_on_purchase_date(
    session_factory: sessionmaker[Session],
) -> None:
    ids = _seed_prerequisites(session_factory)
    draft = _twelve_part_draft(ids, 120_000, current_installment=5)

    result = ExpenseFormViewModel(session_factory).save(draft)

    rows = _rows(session_factory, result.expense_id)
    assert [r[0] for r in rows] == list(range(1, 13))
    for number, amount, paid, dates in rows[:4]:
        assert paid == amount, number
        assert dates == [draft.purchase_date], number


def test_pix_future_installments_stay_pending(
    session_factory: sessionmaker[Session],
) -> None:
    ids = _seed_prerequisites(session_factory)
    draft = _twelve_part_draft(ids, 120_000, current_installment=5)

    result = ExpenseFormViewModel(session_factory).save(draft)

    rows = _rows(session_factory, result.expense_id)
    assert [r[2] for r in rows[5:]] == [0] * 7


def test_previous_payment_date_falls_back_to_each_due_date(
    session_factory: sessionmaker[Session],
) -> None:
    ids = _seed_prerequisites(session_factory)
    draft = replace(
        _twelve_part_draft(ids, 120_000, current_installment=3),
        purchase_date=None,
        user_due_date=date(2026, 11, 20),
    )

    result = ExpenseFormViewModel(session_factory).save(draft)

    rows = _rows(session_factory, result.expense_id)
    assert rows[0][3] == [date(2026, 9, 20)]
    assert rows[1][3] == [date(2026, 10, 20)]


def test_boleto_previous_installments_are_paid_even_though_never_auto_paid(
    session_factory: sessionmaker[Session],
) -> None:
    person_id, category_id, _ = _seed_prerequisites(session_factory)
    with unit_of_work(session_factory) as session:
        boleto_id = PaymentMethodRepository(session).add(name="Boleto", type="boleto")
    draft: ExpenseDraft = replace(
        _twelve_part_draft((person_id, category_id, boleto_id), 30_000, 3),
        payment_method_type="boleto",
        total_installments=3,
        purchase_date=None,
        user_due_date=date(2026, 11, 15),
    )

    result = ExpenseFormViewModel(session_factory).save(draft)

    rows = _rows(session_factory, result.expense_id)
    assert [r[0] for r in rows] == [1, 2, 3]
    assert [r[2] == r[1] for r in rows] == [True, True, False]


def test_split_siblings_each_store_every_installment_with_previous_paid(
    session_factory: sessionmaker[Session],
) -> None:
    ids = _seed_split_prerequisites(session_factory)
    draft = _in_progress_split_draft(ids)

    ExpenseFormViewModel(session_factory).save(draft)

    with unit_of_work(session_factory) as session:
        siblings = ExpenseRepository(session).list_by_period(2026, 9)
    assert len(siblings) == 3
    for sibling in siblings:
        rows = _rows(session_factory, sibling.id)
        assert [r[0] for r in rows] == list(range(1, 13))
        assert all(paid == amount for _, amount, paid, _ in rows[:4])
