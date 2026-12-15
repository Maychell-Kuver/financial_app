"""ExpenseRepository — persistence and period queries for domain Expenses."""

from sqlalchemy.orm import Session

from core.domain import Expense

from db.models import Expense as ExpenseModel
from db.models import ExpenseItem as ExpenseItemModel
from db.repositories._mappers import expense_to_model, model_to_expense
from db.repositories.errors import RecordNotFoundError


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

    def update(self, expense: Expense) -> Expense:
        """Overwrite the mutable columns of an existing expense; keep its id.

        Used by the edit flow (double-click): the expense-level fields (name,
        total, dates, person, debtor, category, payment method, modality) are
        rewritten in place so the installments keep their ids and payments.

        Raises:
            RecordNotFoundError: expense.id is None or no row has that id.
        """
        model = self._require_model(expense.id)
        updated = expense_to_model(expense)
        for column in (
            "group_id", "recurrence_id", "name", "total_amount", "purchase_date", "ref_month",
            "ref_year", "person_id", "debtor_id", "creditor_id", "category_id",
            "payment_method_id", "modality", "total_installments",
        ):
            setattr(model, column, getattr(updated, column))
        self._session.flush()
        return model_to_expense(model)

    def _require_model(self, expense_id: int | None) -> ExpenseModel:
        """Return the row for an id or raise RecordNotFoundError."""
        model = (
            self._session.get(ExpenseModel, expense_id)
            if expense_id is not None
            else None
        )
        if model is None:
            raise RecordNotFoundError("expense", expense_id if expense_id else -1)
        return model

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

    def list_by_group_id(self, group_id: int) -> list[Expense]:
        """Return the parts of one rateio (same ``group_id``), ordered by id.

        Example:
            >>> [e.debtor_id for e in ExpenseRepository(session).list_by_group_id(42)]
            [None, 2, 3]
        """
        rows = (
            self._session.query(ExpenseModel)
            .filter(ExpenseModel.group_id == group_id)
            .order_by(ExpenseModel.id)
            .all()
        )
        return [model_to_expense(row) for row in rows]

    def list_by_recurrence_id(self, recurrence_id: int) -> list[Expense]:
        """Return every expense of one recurring purchase, ordered by id.

        Example:
            >>> len(ExpenseRepository(session).list_by_recurrence_id(42))
            12
        """
        rows = (
            self._session.query(ExpenseModel)
            .filter(ExpenseModel.recurrence_id == recurrence_id)
            .order_by(ExpenseModel.id)
            .all()
        )
        return [model_to_expense(row) for row in rows]

    def delete(self, expense_id: int) -> None:
        """Delete one expense row; its installments and payments go first.

        The schema has no cascade, so the caller removes payments and
        installments before this (a FK error flags a wrong order). The expense's
        items are removed here, since nothing else refers to them.

        Raises:
            RecordNotFoundError: no expense has that id.
        """
        model = self._require_model(expense_id)
        # Items of a detailed purchase have no meaning without their expense.
        self._session.query(ExpenseItemModel).filter(
            ExpenseItemModel.expense_id == model.id
        ).delete()
        self._session.delete(model)
        self._session.flush()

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
