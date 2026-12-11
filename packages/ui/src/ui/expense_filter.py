"""Multi-field filter of the expenses table (pure logic, no Qt).

The filter works on the already-resolved labels of ``InstallmentRow``, so it
needs no database access: the window keeps the period's rows and re-applies the
filter whenever the user changes a combo or the month.
"""

import unicodedata
from dataclasses import dataclass, fields

from ui.dto import InstallmentRow

# Field label shown to the user, in the order the filter bar lays them out.
_FIELD_LABELS: tuple[tuple[str, str], ...] = (
    ("payment_method", "Forma de pagamento"),
    ("category", "Categoria"),
    ("debtor", "Devedor"),
    ("status", "Status"),
)


@dataclass(frozen=True)
class ExpenseFilter:
    """The chosen value per field; ``None`` means "Todos" (no restriction).

    Example:
        >>> ExpenseFilter(payment_method="Nubank", debtor="Ana")
    """

    payment_method: str | None = None
    category: str | None = None
    debtor: str | None = None
    status: str | None = None


@dataclass(frozen=True)
class FilterOptions:
    """The distinct values available per field, each sorted alphabetically."""

    payment_methods: tuple[str, ...]
    categories: tuple[str, ...]
    debtors: tuple[str, ...]
    statuses: tuple[str, ...]


def _row_values(row: InstallmentRow) -> tuple[str, str, str, str]:
    """The row's value for each filter field, in ``_FIELD_LABELS`` order."""
    return (row.payment_method_label, row.category_label, row.debtor_label, row.status)


def _chosen_values(expense_filter: ExpenseFilter) -> tuple[str | None, ...]:
    """The filter's value per field, in ``_FIELD_LABELS`` order."""
    return tuple(getattr(expense_filter, field.name) for field in fields(expense_filter))


def _matches(row: InstallmentRow, chosen: tuple[str | None, ...]) -> bool:
    """True when every chosen (non-None) value equals the row's value."""
    pairs = zip(chosen, _row_values(row), strict=True)
    return all(wanted is None or wanted == actual for wanted, actual in pairs)


def apply_filter(
    rows: list[InstallmentRow], expense_filter: ExpenseFilter
) -> list[InstallmentRow]:
    """Keep the rows matching every chosen field (AND), preserving their order."""
    chosen = _chosen_values(expense_filter)
    return [row for row in rows if _matches(row, chosen)]


def _alphabetical_key(text: str) -> str:
    """Sort key ignoring case and accents, so "Ágora" sorts with the A's."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _sorted_distinct(values: list[str]) -> tuple[str, ...]:
    """Distinct non-blank values in alphabetical order."""
    return tuple(sorted({v for v in values if v}, key=_alphabetical_key))


def filter_options(rows: list[InstallmentRow]) -> FilterOptions:
    """The values the combos offer for these rows (blank values are left out)."""
    columns = list(zip(*(_row_values(row) for row in rows), strict=True))
    if not columns:
        return FilterOptions((), (), (), ())
    payment_methods, categories, debtors, statuses = (
        _sorted_distinct(list(column)) for column in columns
    )
    return FilterOptions(payment_methods, categories, debtors, statuses)


def is_active(expense_filter: ExpenseFilter) -> bool:
    """True when at least one field restricts the rows."""
    return any(value is not None for value in _chosen_values(expense_filter))


def empty_message(expense_filter: ExpenseFilter) -> str:
    """Explain that no expense matches the active fields.

    Example:
        >>> empty_message(ExpenseFilter(debtor="Ana"))
        'Nenhum gasto neste mês com Devedor: Ana'
    """
    chosen = _chosen_values(expense_filter)
    parts = [
        f"{label}: {value}"
        for (_, label), value in zip(_FIELD_LABELS, chosen, strict=True)
        if value is not None
    ]
    return "Nenhum gasto neste mês com " + " e ".join(parts)
