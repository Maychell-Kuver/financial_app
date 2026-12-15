"""ExpenseItemRepository — the items of a detailed purchase."""

from sqlalchemy.orm import Session

from core.domain import ExpenseItem

from db.models import ExpenseItem as ExpenseItemModel


def _to_model(expense_id: int, item: ExpenseItem) -> ExpenseItemModel:
    return ExpenseItemModel(
        expense_id=expense_id,
        product_id=item.product_id,
        quantity_base=item.quantity_base,
        unit_input=item.unit_input,
        amount=item.amount,
        group_id=item.group_id,
        subgroup_id=item.subgroup_id,
    )


def _to_domain(model: ExpenseItemModel) -> ExpenseItem:
    return ExpenseItem(
        id=model.id,
        expense_id=model.expense_id,
        product_id=model.product_id,
        quantity_base=model.quantity_base,
        unit_input=model.unit_input,
        amount=model.amount,
        group_id=model.group_id,
        subgroup_id=model.subgroup_id,
    )


class ExpenseItemRepository:
    """Add, list, replace and delete the items of one expense."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add_many(self, expense_id: int, items: list[ExpenseItem]) -> list[ExpenseItem]:
        """Insert ``items`` for the expense and return them with ids populated.

        Example:
            >>> ExpenseItemRepository(session).add_many(7, [item])[0].expense_id
            7
        """
        models = [_to_model(expense_id, item) for item in items]
        self._session.add_all(models)
        self._session.flush()
        return [_to_domain(model) for model in models]

    def list_by_expense(self, expense_id: int) -> list[ExpenseItem]:
        """Items of the expense in insertion order (empty for a simple expense)."""
        rows = (
            self._session.query(ExpenseItemModel)
            .filter(ExpenseItemModel.expense_id == expense_id)
            .order_by(ExpenseItemModel.id)
            .all()
        )
        return [_to_domain(row) for row in rows]

    def replace_for_expense(
        self, expense_id: int, items: list[ExpenseItem]
    ) -> list[ExpenseItem]:
        """Swap every item of the expense for ``items`` (used by the edit)."""
        self.delete_by_expense(expense_id)
        return self.add_many(expense_id, items)

    def delete_by_expense(self, expense_id: int) -> int:
        """Delete every item of the expense; return how many were removed."""
        removed = (
            self._session.query(ExpenseItemModel)
            .filter(ExpenseItemModel.expense_id == expense_id)
            .delete()
        )
        self._session.flush()
        return removed
