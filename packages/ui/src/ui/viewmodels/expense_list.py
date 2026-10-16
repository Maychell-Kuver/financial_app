"""ExpenseListViewModel — the expenses of a period as read-only Row DTOs.

Lists a period's expenses through ``ExpenseRepository.list_by_period`` and maps
each ``core.domain.Expense`` to an ``ui.dto.ExpenseRow`` via the pure
``map_expense_to_row`` function. Payment-method and category labels are
resolved from a ``RefLookup`` (id→name dicts the caller builds once from the
reference lists).

Serves Requirement 8.1 (period expenses mapped to Row DTOs), Requirement 8.2
(resolved labels + debtor marking) and Requirement 8.3 (empty period → []),
honouring Requirements 2.1/2.2 (no Qt, persistence only through db.repositories).
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from core.domain import Expense

from db.repositories import ExpenseRepository

from ui.dto import ExpenseRow
from ui.formatting import centavos_to_reais_str


@dataclass(frozen=True)
class RefLookup:
    """id→name lookups for resolving row labels, built once from references.

    Example:
        >>> RefLookup(payment_methods={1: "Pix"}, categories={2: "Mercado"})
        RefLookup(payment_methods={1: 'Pix'}, categories={2: 'Mercado'})
    """

    payment_methods: dict[int, str]
    categories: dict[int, str]


def map_expense_to_row(
    expense: Expense, payment_method_label: str, category_label: str
) -> ExpenseRow:
    """Map an Expense to a display ExpenseRow (pure: no Qt, no DB).

    The caller resolves the labels and passes them in; the amount is rendered
    as pt-BR reais and the row is a debtor part when ``debtor_id`` is set.
    """
    return ExpenseRow(
        name=expense.name,
        amount_display=centavos_to_reais_str(expense.total_amount),
        payment_method_label=payment_method_label,
        category_label=category_label,
        installments=expense.total_installments,
        is_debtor_part=expense.debtor_id is not None,
    )


class ExpenseListViewModel:
    """Expose a period's expenses as read-only ExpenseRows for the table.

    Reads through ``ExpenseRepository.list_by_period`` and resolves labels from
    the injected ``RefLookup``. Returns [] (never None) for an empty period.
    """

    def __init__(self, session: Session, refs: RefLookup) -> None:
        self._session = session
        self._refs = refs

    def rows_for_period(self, year: int, month: int) -> list[ExpenseRow]:
        """Return the ExpenseRows for every expense in the (year, month)."""
        expenses = ExpenseRepository(self._session).list_by_period(year, month)
        return [self._to_row(expense) for expense in expenses]

    def _to_row(self, expense: Expense) -> ExpenseRow:
        """Resolve the labels for one expense and map it to an ExpenseRow."""
        payment_method_label = self._refs.payment_methods.get(
            expense.payment_method_id, ""
        )
        category_label = self._refs.categories.get(expense.category_id, "")
        return map_expense_to_row(expense, payment_method_label, category_label)
