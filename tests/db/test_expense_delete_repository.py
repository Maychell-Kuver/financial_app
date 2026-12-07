"""Expense/Installment repositories: recurrence_id, delete and renumbering."""

import pytest
from sqlalchemy.orm import Session

from core.domain import Payment
from datetime import date

from db.repositories import (
    ExpenseRepository,
    InstallmentRepository,
    PaymentRepository,
)
from db.repositories.errors import RecordNotFoundError

from tests.db.delete_support import add_expense, add_installments, seed_refs


def test_recurrence_id_round_trips_through_add_and_get(session: Session) -> None:
    refs = seed_refs(session)

    expense_id = add_expense(session, refs, recurrence_id=4242)

    assert ExpenseRepository(session).get(expense_id).recurrence_id == 4242


def test_recurrence_id_defaults_to_none(session: Session) -> None:
    refs = seed_refs(session)

    expense_id = add_expense(session, refs)

    assert ExpenseRepository(session).get(expense_id).recurrence_id is None


def test_update_persists_recurrence_id(session: Session) -> None:
    refs = seed_refs(session)
    repo = ExpenseRepository(session)
    expense = repo.get(add_expense(session, refs))
    expense.recurrence_id = 99

    repo.update(expense)

    assert repo.get(expense.id).recurrence_id == 99


def test_list_by_recurrence_id_returns_only_that_series_ordered_by_id(
    session: Session,
) -> None:
    refs = seed_refs(session)
    first = add_expense(session, refs, "a", recurrence_id=7)
    add_expense(session, refs, "b", recurrence_id=8)
    second = add_expense(session, refs, "c", recurrence_id=7)
    add_expense(session, refs, "d")

    found = ExpenseRepository(session).list_by_recurrence_id(7)

    assert [e.id for e in found] == [first, second]


def test_list_by_unknown_recurrence_id_is_empty(session: Session) -> None:
    assert ExpenseRepository(session).list_by_recurrence_id(31337) == []


def test_delete_removes_the_expense_row(session: Session) -> None:
    refs = seed_refs(session)
    repo = ExpenseRepository(session)
    expense_id = add_expense(session, refs)

    repo.delete(expense_id)

    assert repo.get(expense_id) is None


def test_delete_of_an_unknown_expense_raises(session: Session) -> None:
    with pytest.raises(RecordNotFoundError):
        ExpenseRepository(session).delete(987_654)


def test_installment_delete_removes_only_that_installment(session: Session) -> None:
    refs = seed_refs(session)
    expense_id = add_expense(session, refs, total_installments=3)
    ids = add_installments(session, expense_id, 3)
    repo = InstallmentRepository(session)

    repo.delete(ids[1])

    assert [i.id for i in repo.list_by_expense(expense_id)] == [ids[0], ids[2]]


def test_installment_delete_of_an_unknown_id_raises(session: Session) -> None:
    with pytest.raises(RecordNotFoundError):
        InstallmentRepository(session).delete(987_654)


def test_delete_by_expense_removes_every_installment_and_counts_them(
    session: Session,
) -> None:
    refs = seed_refs(session)
    mine = add_expense(session, refs, "mine", total_installments=3)
    other = add_expense(session, refs, "other", total_installments=2)
    add_installments(session, mine, 3)
    add_installments(session, other, 2)
    repo = InstallmentRepository(session)

    removed = repo.delete_by_expense(mine)

    assert removed == 3
    assert repo.list_by_expense(mine) == []
    assert len(repo.list_by_expense(other)) == 2


def test_renumber_rewrites_only_the_number(session: Session) -> None:
    refs = seed_refs(session)
    expense_id = add_expense(session, refs, total_installments=3)
    ids = add_installments(session, expense_id, 3)
    repo = InstallmentRepository(session)
    before = repo.get(ids[2])

    repo.renumber(ids[2], 2)

    after = repo.get(ids[2])
    assert after.number == 2
    assert (after.amount, after.due_date) == (before.amount, before.due_date)


def test_renumber_of_an_unknown_id_raises(session: Session) -> None:
    with pytest.raises(RecordNotFoundError):
        InstallmentRepository(session).renumber(987_654, 1)


def test_payments_must_be_removed_before_their_installment(session: Session) -> None:
    refs = seed_refs(session)
    expense_id = add_expense(session, refs)
    installment_id = add_installments(session, expense_id, 1)[0]
    payments = PaymentRepository(session)
    payments.add(Payment(installment_id=installment_id, date=date(2026, 12, 10), amount=501))

    payments.delete_by_installment(installment_id)
    InstallmentRepository(session).delete(installment_id)
    ExpenseRepository(session).delete(expense_id)

    assert ExpenseRepository(session).get(expense_id) is None
