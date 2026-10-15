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
