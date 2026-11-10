"""ExpenseRepository — persistence and period queries for domain Expenses."""

from sqlalchemy.orm import Session

from core.domain import Expense

from db.models import Expense as ExpenseModel
from db.repositories._mappers import expense_to_model, model_to_expense


class ExpenseRepository:
    """CRUD and period listing for expenses, in core.domain.Expense terms."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, expense: Expense) -> Expense:
        """Insert an expense and return it with its generated id populated."""
        model = expense_to_model(expense)
        self._session.add(model)
        self._session.flush()
        return model_to_expense(model)

    def get(self, expense_id: int) -> Expense | None:
        """Return the domain Expense for an id, or None if it does not exist."""
        model = self._session.get(ExpenseModel, expense_id)
        return model_to_expense(model) if model is not None else None

    def list_by_period(self, year: int, month: int) -> list[Expense]:
        """Return every expense whose ref_year/ref_month match the period."""
        rows = (
            self._session.query(ExpenseModel)
            .filter(
                ExpenseModel.ref_year == year,
                ExpenseModel.ref_month == month,
            )
            .all()
        )
        return [model_to_expense(row) for row in rows]

    def list_by_ids(self, ids: list[int]) -> dict[int, Expense]:
        """Return a dict mapping each found id to its domain Expense.

        Used by the installment listing to resolve the parent expense of a set
        of installments in a single query (avoids N+1 lookups). Ids with no row
        are simply absent from the result; an empty input returns {}.
        """
        if not ids:
            return {}
        rows = (
            self._session.query(ExpenseModel)
            .filter(ExpenseModel.id.in_(ids))
            .all()
        )
        return {row.id: model_to_expense(row) for row in rows}

    def count_by_payment_method(self, payment_method_id: int) -> int:
        """Return how many expenses are linked to a payment method.

        Backs the "delete card" guard (Requirements 5.6, 5.3): a card whose
        payment method still has expenses must not be removed.

        Example:
            >>> ExpenseRepository(session).count_by_payment_method(1)
            3
        """
        return (
            self._session.query(ExpenseModel)
            .filter(ExpenseModel.payment_method_id == payment_method_id)
            .count()
        )
