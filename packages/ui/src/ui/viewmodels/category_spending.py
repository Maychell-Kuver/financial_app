"""CategorySpendingViewModel — the spending per category in a month.

Sums the installments whose competence is the selected (year, month) per
category. Every bill counts: paid or unpaid, and including debtor parts
(expenses with a ``debtor_id``), per the user's request after the first
release left "Devem" bills out of the chart. Qt-free; persistence only through ``db.repositories``.
"""

from sqlalchemy.orm import Session

from core.domain import Expense, Installment

from db.repositories import ExpenseRepository, InstallmentRepository

from ui.dto import CategorySlice
from ui.formatting import centavos_to_reais_str

_UNKNOWN_CATEGORY_LABEL = "Sem categoria"
_PERCENT_UNITS = 1000  # tenths of a percent, so 100,0% == 1000


def split_tenths_of_percent(amounts: list[int]) -> list[int]:
    """Share of each amount in tenths of a percent, summing exactly to 1000.

    Uses the largest-remainder method so rounding never makes the total drift.
    Returns [] for an empty list. Raises ``ValueError`` if the total is not
    positive.

    Example:
        >>> split_tenths_of_percent([1, 1, 1])
        [334, 333, 333]
    """
    if not amounts:
        return []
    total = sum(amounts)
    if total <= 0:
        raise ValueError(f"Total de gastos inválido: {total!r}. Esperado: > 0.")
    quotients = [divmod(a * _PERCENT_UNITS, total) for a in amounts]
    shares = [q for q, _ in quotients]
    missing = _PERCENT_UNITS - sum(shares)
    by_remainder = sorted(range(len(amounts)), key=lambda i: -quotients[i][1])
    for index in by_remainder[:missing]:
        shares[index] += 1
    return shares


def format_tenths_of_percent(tenths: int) -> str:
    """Render tenths of a percent as pt-BR text, e.g. 455 -> '45,5%'."""
    return f"{tenths // 10},{tenths % 10}%"


class CategorySpendingViewModel:
    """Expose a month's spending per category as ``CategorySlice`` DTOs.

    ``category_names`` maps every category id to its name; it also defines the
    stable color order. Example:
        >>> CategorySpendingViewModel(session, {1: "Mercado"}).slices_for_period(2026, 11)
        [CategorySlice(category_label='Mercado', ...)]
    """

    def __init__(self, session: Session, category_names: dict[int, str]) -> None:
        self._session = session
        self._category_names = category_names

    def slices_for_period(self, year: int, month: int) -> list[CategorySlice]:
        """Return the slices for the competence month, largest first; [] if none."""
        totals = self._totals_by_category(year, month)
        ranked = sorted(totals.items(), key=lambda item: -item[1])
        shares = split_tenths_of_percent([amount for _, amount in ranked])
        return [
            self._to_slice(category_id, amount, share)
            for (category_id, amount), share in zip(ranked, shares)
        ]

    def _totals_by_category(self, year: int, month: int) -> dict[int, int]:
        """Sum the installment amounts per category id."""
        installments = InstallmentRepository(
            self._session
        ).list_by_reference_period(year, month)
        expenses = self._expenses_for(installments)
        totals: dict[int, int] = {}
        for installment in installments:
            expense = expenses.get(installment.expense_id)
            if expense is None:
                continue
            totals[expense.category_id] = (
                totals.get(expense.category_id, 0) + installment.amount
            )
        return totals

    def _expenses_for(self, installments: list[Installment]) -> dict[int, Expense]:
        """Resolve the parent expenses of the installments in one query."""
        ids = list({inst.expense_id for inst in installments})
        return ExpenseRepository(self._session).list_by_ids(ids)

    def _to_slice(self, category_id: int, amount: int, share: int) -> CategorySlice:
        """Build the display DTO for one category total."""
        return CategorySlice(
            category_label=self._category_names.get(
                category_id, _UNKNOWN_CATEGORY_LABEL
            ),
            amount_cents=amount,
            amount_display=centavos_to_reais_str(amount),
            percent_display=format_tenths_of_percent(share),
            color_index=self._color_index(category_id),
        )

    def _color_index(self, category_id: int) -> int:
        """Position of the category in the id-ordered full list (stable color)."""
        ordered = sorted(self._category_names)
        if category_id not in ordered:
            return len(ordered)
        return ordered.index(category_id)
