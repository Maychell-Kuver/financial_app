"""InstallmentRepository.list_by_reference_period — listing by competence month.

The monthly listing groups installments by competence (reference_year /
reference_month), not by the due_date month (credit-card-competence-month-fix,
Requirements 2.3, 3.1, 3.4). A credit installment bought on 10/11/2026 is due
11/12/2026 but belongs to November.

RED state: ``list_by_reference_period`` and the ``reference_month`` /
``reference_year`` fields on ``Installment`` do not exist yet.
"""

from datetime import date

from sqlalchemy.orm import Session

from core.domain import Expense, Installment
from db.repositories import (
    CategoryRepository,
    ExpenseRepository,
    InstallmentRepository,
    PaymentMethodRepository,
    PersonRepository,
)


def _seed_expense(session: Session) -> Expense:
    """Persist a minimal expense (fresh person/category/method) and return it."""
    person_id = PersonRepository(session).add(name="Sueli")
    category_id = CategoryRepository(session).add(name="Mercado", requires_debtor=False)
    method_id = PaymentMethodRepository(session).add(name="Dinheiro", type="cash")
    return ExpenseRepository(session).add(
        Expense(
            name="Compra",
            total_amount=30_000,
            ref_month=11,
            ref_year=2026,
            person_id=person_id,
            category_id=category_id,
            payment_method_id=method_id,
            total_installments=3,
        )
    )


def _add_installment(
    session: Session,
    expense_id: int,
    number: int,
    due_date: date,
    competence: tuple[int, int] | None,
) -> Installment:
    """Persist an installment; competence is (year, month) or None to derive."""
    year, month = competence if competence is not None else (None, None)
    return InstallmentRepository(session).add(
        Installment(
            expense_id=expense_id,
            number=number,
            amount=10_000,
            due_date=due_date,
            reference_month=month,
            reference_year=year,
        )
    )


def test_filters_by_competence_not_by_due_month(session: Session) -> None:
    """Due 11/12/2026 with competence November appears in November only."""
    expense = _seed_expense(session)
    _add_installment(session, expense.id, 1, date(2026, 12, 11), (2026, 11))
    repo = InstallmentRepository(session)

    november = repo.list_by_reference_period(2026, 11)
    december = repo.list_by_reference_period(2026, 12)

    assert [r.number for r in november] == [1]
    assert november[0].due_date == date(2026, 12, 11)
    assert december == []


def test_filters_by_year_as_well_as_month(session: Session) -> None:
    """Same month in a different year is not returned."""
    expense = _seed_expense(session)
    _add_installment(session, expense.id, 1, date(2026, 12, 11), (2026, 11))
    _add_installment(session, expense.id, 2, date(2027, 12, 11), (2027, 11))

    rows = InstallmentRepository(session).list_by_reference_period(2027, 11)

    assert [r.number for r in rows] == [2]


def test_orders_by_due_date_then_number(session: Session) -> None:
    """Rows of one competence are ordered by due_date, then by number."""
    expense = _seed_expense(session)
    _add_installment(session, expense.id, 3, date(2026, 12, 20), (2026, 11))
    _add_installment(session, expense.id, 2, date(2026, 12, 11), (2026, 11))
    _add_installment(session, expense.id, 1, date(2026, 12, 11), (2026, 11))

    rows = InstallmentRepository(session).list_by_reference_period(2026, 11)

    assert [r.number for r in rows] == [1, 2, 3]


def test_empty_period_returns_empty_list(session: Session) -> None:
    """A competence with no installments returns [] (never None)."""
    assert InstallmentRepository(session).list_by_reference_period(2026, 1) == []


def test_non_credit_row_without_competence_uses_due_month(session: Session) -> None:
    """Saved without competence, the row is listed in its due_date month."""
    expense = _seed_expense(session)
    _add_installment(session, expense.id, 1, date(2026, 10, 10), None)
    repo = InstallmentRepository(session)

    rows = repo.list_by_reference_period(2026, 10)

    assert [r.number for r in rows] == [1]
    assert (rows[0].reference_year, rows[0].reference_month) == (2026, 10)


def test_list_by_due_period_still_groups_by_due_month(session: Session) -> None:
    """The legacy due-month query keeps working next to the new one."""
    expense = _seed_expense(session)
    _add_installment(session, expense.id, 1, date(2026, 12, 11), (2026, 11))
    repo = InstallmentRepository(session)

    assert [r.number for r in repo.list_by_due_period(2026, 12)] == [1]
    assert repo.list_by_due_period(2026, 11) == []
