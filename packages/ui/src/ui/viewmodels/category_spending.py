"""CategorySpendingViewModel — the spending per category in a month.

Sums the installments whose competence is the selected (year, month) per
category. Every bill counts: paid or unpaid, and including debtor parts
(expenses with a ``debtor_id``), per the user's request after the first
release left "Devem" bills out of the chart. Debtor parts count only their
open (unpaid) amount, so what a debtor already paid leaves the chart; a fully
paid debtor part has no entry. Qt-free; persistence only through ``db.repositories``.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from core.domain import Expense, Installment

from db.repositories import ExpenseRepository, InstallmentRepository, PaymentRepository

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


@dataclass(frozen=True)
class SpendEntry:
    """One installment of the month with its parent expense.

    ``amount`` is the installment amount in centavos (not the expense total).
    """

    expense: Expense
    amount: int


def period_entries(session: Session, year: int, month: int) -> list[SpendEntry]:
    """Read the installments of a competence month with their expenses.

    Installments whose parent expense is missing are skipped. For expenses with
    a debtor the entry ``amount`` is the open amount (see ``open_amount``) and
    entries that end up at 0 are dropped.

    Example:
        >>> [e.amount for e in period_entries(session, 2026, 11)]
        [10000]
    """
    installments = InstallmentRepository(session).list_by_reference_period(
        year, month
    )
    ids = list({inst.expense_id for inst in installments})
    expenses = ExpenseRepository(session).list_by_ids(ids)
    paid = PaymentRepository(session).total_paid_for_installments(
        [inst.id for inst in installments if inst.id is not None]
    )
    entries = [
        SpendEntry(expenses[inst.expense_id], _counted_amount(inst, expenses, paid))
        for inst in installments
        if inst.expense_id in expenses
    ]
    return [entry for entry in entries if entry.amount > 0]


def open_amount(amount: int, paid: int) -> int:
    """Part of an installment still unpaid; an overpayment is capped at ``amount``.

    Example:
        >>> open_amount(36_120, 18_500)
        17620
    """
    return amount - min(paid, amount)


def _counted_amount(
    inst: Installment, expenses: dict[int, Expense], paid: dict[int, int]
) -> int:
    """Full amount for the owner's own part; only the open amount for a debtor part."""
    if expenses[inst.expense_id].debtor_id is None:
        return inst.amount
    return open_amount(inst.amount, paid.get(inst.id, 0))


def totals_by_category(entries: list[SpendEntry]) -> dict[int, int]:
    """Sum the entry amounts per category id."""
    totals: dict[int, int] = {}
    for entry in entries:
        category_id = entry.expense.category_id
        totals[category_id] = totals.get(category_id, 0) + entry.amount
    return totals


def category_label(category_names: dict[int, str], category_id: int) -> str:
    """Name of the category, or a placeholder when it is unknown."""
    return category_names.get(category_id, _UNKNOWN_CATEGORY_LABEL)


def color_index_for(category_names: dict[int, str], category_id: int) -> int:
    """Position of the category in the id-ordered full list (stable color)."""
    ordered = sorted(category_names)
    if category_id not in ordered:
        return len(ordered)
    return ordered.index(category_id)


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
        totals = totals_by_category(period_entries(self._session, year, month))
        ranked = sorted(totals.items(), key=lambda item: -item[1])
        shares = split_tenths_of_percent([amount for _, amount in ranked])
        return [
            self._to_slice(category_id, amount, share)
            for (category_id, amount), share in zip(ranked, shares)
        ]

    def _to_slice(self, category_id: int, amount: int, share: int) -> CategorySlice:
        """Build the display DTO for one category total."""
        return CategorySlice(
            category_label=category_label(self._category_names, category_id),
            amount_cents=amount,
            amount_display=centavos_to_reais_str(amount),
            percent_display=format_tenths_of_percent(share),
            color_index=color_index_for(self._category_names, category_id),
        )