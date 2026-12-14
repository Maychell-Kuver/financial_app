"""Click-to-sort ordering of the expenses table.

A header click cycles a column ascending -> descending -> out. Columns combine in
the order they entered; with none chosen the table falls back to due date
ascending. Only the chosen criteria order the rows, so ties keep the loaded
order. Pure functions over ``InstallmentRow`` sort keys, no Qt here.
"""

from datetime import date
from enum import Enum
from typing import NamedTuple

from ui.dto import InstallmentRow
from ui.sorting import alpha_key

# Column positions of the main table (same order as its headers).
COL_NAME = 0
COL_INSTALLMENT = 1
COL_AMOUNT = 2
COL_DUE_DATE = 3
COL_PAYMENT_METHOD = 4
COL_CATEGORY = 5
COL_DEBTOR = 6
COL_STATUS = 7

# Urgent first: what needs attention sorts ahead of what is settled.
STATUS_ORDER: dict[str, int] = {"Vencido": 0, "Pendente": 1, "Pago": 2}

SortValue = int | str | date


class SortDirection(Enum):
    """Ascending or descending order of one column."""

    ASC = "asc"
    DESC = "desc"


class SortCriterion(NamedTuple):
    """One chosen column and its direction."""

    column: int
    direction: SortDirection


SortState = tuple[SortCriterion, ...]

_DEFAULT_STATE: SortState = (SortCriterion(COL_DUE_DATE, SortDirection.ASC),)


def cycle_sort(state: SortState, column: int) -> SortState:
    """Advance ``column`` one step: new -> ASC (last), ASC -> DESC, DESC -> out.

    Example:
        >>> cycle_sort((), COL_AMOUNT)[0].direction is SortDirection.ASC
        True
    """
    for position, criterion in enumerate(state):
        if criterion.column != column:
            continue
        before, after = state[:position], state[position + 1 :]
        if criterion.direction is SortDirection.DESC:
            return before + after
        return before + (SortCriterion(column, SortDirection.DESC),) + after
    return state + (SortCriterion(column, SortDirection.ASC),)


def _value_of(row: InstallmentRow, column: int) -> SortValue | None:
    """The real value a column sorts by; ``None`` when the row has none."""
    if column == COL_DUE_DATE:
        return row.due_date
    if column == COL_AMOUNT:
        return row.amount_cents
    if column == COL_INSTALLMENT:
        return row.installment_number
    if column == COL_STATUS:
        # A rateio summary's text ("1 de 2 pagas") has no order: use its worst part.
        return STATUS_ORDER.get(row.sort_status or row.status, len(STATUS_ORDER))
    texts = {
        COL_NAME: row.name,
        COL_PAYMENT_METHOD: row.payment_method_label,
        COL_CATEGORY: row.category_label,
        COL_DEBTOR: row.person_label,
    }
    return alpha_key(texts[column])


def _sort_by(
    rows: list[InstallmentRow], criterion: SortCriterion
) -> list[InstallmentRow]:
    """Stable sort by one criterion; rows without a value always go last."""
    descending = criterion.direction is SortDirection.DESC
    present, missing = 0, 1
    if descending:  # reverse=True flips the flag too, so swap it to keep "last"
        present, missing = 1, 0

    def key(row: InstallmentRow) -> tuple[int, SortValue]:
        value = _value_of(row, criterion.column)
        return (missing, 0) if value is None else (present, value)

    return sorted(rows, key=key, reverse=descending)


def sort_rows(rows: list[InstallmentRow], state: SortState) -> list[InstallmentRow]:
    """Return ``rows`` ordered by ``state`` (due date ascending when empty).

    The last criterion is applied first; each later pass is stable, so the
    first criterion ends up as the main key. The input list is untouched.

    Example:
        >>> sort_rows([], ())
        []
    """
    ordered = list(rows)
    for criterion in reversed(state or _DEFAULT_STATE):
        ordered = _sort_by(ordered, criterion)
    return ordered
