"""Shared setup for the expense-delete tests (test code only).

Expenses are created through the real ``ExpenseFormViewModel.save`` so the
delete tests start from exactly what the app persists.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from core.domain import Payment
from db.models import Expense as ExpenseModel
from db.models import Installment as InstallmentModel
from db.models import Payment as PaymentModel
from db.repositories import ExpenseRepository, PaymentRepository

from tests.ui.edit_support import edit_draft, installment_ids
from ui.dto import ExpenseDraft
from ui.unit_of_work import unit_of_work
from ui.viewmodels.expense_form import ExpenseFormViewModel

SessionFactory = sessionmaker[Session]
RECURRING_MONTHS = [(2026, 11), (2026, 12), (2027, 1)]


def count_rows(session_factory: SessionFactory, model: type) -> int:
    """How many rows a mapped table has right now."""
    with unit_of_work(session_factory) as session:
        return session.query(model).count()


def counts(session_factory: SessionFactory) -> tuple[int, int, int]:
    """(expenses, installments, payments) currently stored."""
    return (
        count_rows(session_factory, ExpenseModel),
        count_rows(session_factory, InstallmentModel),
        count_rows(session_factory, PaymentModel),
    )


def add_manual_payment(
    session_factory: SessionFactory, installment_id: int, amount: int = 1_000
) -> None:
    """Register a payment the auto-payment rule does not explain."""
    with unit_of_work(session_factory) as session:
        PaymentRepository(session).add(
            Payment(installment_id=installment_id, date=date(2026, 11, 25), amount=amount)
        )


def save_recurring_boleto(
    session_factory: SessionFactory, refs: dict[str, int], months: int = 3
) -> ExpenseDraft:
    """Save a boleto of R$ 50,00 repeated ``months`` times from Nov/2026."""
    draft = edit_draft(refs, "boleto", name="Internet", amount=5_000)
    draft.recurrence_months = months
    result = ExpenseFormViewModel(session_factory).save(draft)
    assert result.ok, result.errors
    return draft


def recurring_installment_ids(
    session_factory: SessionFactory, months: list[tuple[int, int]] = RECURRING_MONTHS
) -> list[int]:
    """First installment id of the (single) expense of each month, in order."""
    found: list[int] = []
    for year, month in months:
        with unit_of_work(session_factory) as session:
            expenses = ExpenseRepository(session).list_by_period(year, month)
        found.extend(installment_ids(session_factory, e.id)[0] for e in expenses)
    return found


def expense_ids_by_month(
    session_factory: SessionFactory, months: list[tuple[int, int]] = RECURRING_MONTHS
) -> list[int]:
    """Ids of every expense (all parts) whose competence is in the months."""
    found: list[int] = []
    for year, month in months:
        with unit_of_work(session_factory) as session:
            found.extend(e.id for e in ExpenseRepository(session).list_by_period(year, month))
    return found


@contextmanager
def failing_expense_delete(session_factory: SessionFactory) -> Iterator[None]:
    """Make any ``DELETE FROM expense`` fail, to prove the transaction rolls back."""
    engine = session_factory.kw["bind"]

    def _boom(conn, cursor, statement, parameters, context, executemany) -> None:  # noqa: ANN001
        if statement.lstrip().upper().startswith("DELETE FROM EXPENSE"):
            raise OperationalError(statement, parameters, Exception("disk I/O error"))

    event.listen(engine, "before_cursor_execute", _boom)
    try:
        yield
    finally:
        event.remove(engine, "before_cursor_execute", _boom)
