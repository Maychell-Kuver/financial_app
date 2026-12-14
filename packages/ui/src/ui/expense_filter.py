"""Multi-field filter of the expenses table (pure logic, no Qt).

The filter works on the already-resolved labels of ``InstallmentRow``, so it
needs no database access: the window keeps the period's rows and re-applies the
filter whenever the user changes a combo or the month.
"""

from dataclasses import dataclass, fields

from ui.dto import InstallmentRow
from ui.formatting import centavos_to_reais_str
from ui.sorting import alpha_key

# Order the totals breakdown lists the statuses in (most urgent first).
_STATUS_ORDER: tuple[str, ...] = ("Vencido", "Pendente", "Pago")

# Plural used in the totals text, e.g. "R$ 5,00 pendentes".
_STATUS_PLURAL: dict[str, str] = {
    "Vencido": "vencidos",
    "Pendente": "pendentes",
    "Pago": "pagos",
}

# Field label shown to the user, in the order the filter bar lays them out.
_FIELD_LABELS: tuple[tuple[str, str], ...] = (
    ("payment_method", "Forma de pagamento"),
    ("category", "Categoria"),
    ("debtor", "Pessoa"),  # field name kept; the column now holds debtor-or-owner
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
    return (row.payment_method_label, row.category_label, row.person_label, row.status)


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


def _sorted_distinct(values: list[str]) -> tuple[str, ...]:
    """Distinct non-blank values in alphabetical order ("Ágora" sorts with the A's)."""
    return tuple(sorted({v for v in values if v}, key=alpha_key))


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
        'Nenhum gasto neste mês com Pessoa: Ana'
    """
    chosen = _chosen_values(expense_filter)
    parts = [
        f"{label}: {value}"
        for (_, label), value in zip(_FIELD_LABELS, chosen, strict=True)
        if value is not None
    ]
    return "Nenhum gasto neste mês com " + " e ".join(parts)


@dataclass(frozen=True)
class TotalsSummary:
    """The money of a set of rows: the total and its split per status.

    ``by_status`` lists only the statuses that have rows, ordered Vencido,
    Pendente, Pago.

    Example:
        >>> TotalsSummary(1_000, (("Pago", 1_000),)).total_cents
        1000
    """

    total_cents: int
    by_status: tuple[tuple[str, int], ...]


def summarize_totals(rows: list[InstallmentRow]) -> TotalsSummary:
    """Sum ``amount_cents`` of the rows, overall and per status.

    Example:
        >>> summarize_totals([]).total_cents
        0
    """
    per_status = {status: 0 for status in _STATUS_ORDER}
    seen: set[str] = set()
    for row in rows:
        per_status[row.status] = per_status.get(row.status, 0) + row.amount_cents
        seen.add(row.status)
    by_status = tuple((s, per_status[s]) for s in per_status if s in seen)
    return TotalsSummary(sum(cents for _, cents in by_status), by_status)


def format_totals(summary: TotalsSummary) -> str:
    """Render the money of the summary: the total and the per-status amounts.

    Statuses keep the ``by_status`` order and the ones with zero amount are
    left out. The count of expenses is added by the filter bar, not here.

    Example:
        >>> format_totals(TotalsSummary(1_000, (("Pago", 1_000),)))
        'R$ 10,00 (R$ 10,00 pagos)'
    """
    text = centavos_to_reais_str(summary.total_cents)
    parts = [
        f"{centavos_to_reais_str(cents)} {_STATUS_PLURAL.get(status, status)}"
        for status, cents in summary.by_status
        if cents != 0
    ]
    if not parts:
        return text
    return f"{text} ({' e '.join(parts)})"
