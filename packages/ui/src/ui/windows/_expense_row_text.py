"""The cell texts of one row of the expenses table, rateio rows included.

A rateio summary row carries a disclosure mark (▸ collapsed, ▾ expanded) before
its name; its parts, listed under it when expanded, are indented and show who
holds each part in the Pessoa column (the owner's part too).
"""

from ui.disclosure import CHILD_INDENT, COLLAPSED_MARK, EXPANDED_MARK
from ui.dto import InstallmentRow
from ui.expense_grouping import GroupKey, group_key, is_summary


def name_text(row: InstallmentRow, expanded: set[GroupKey]) -> str:
    """The Nome cell: plain for a normal row, marked for a summary, indented for a part.

    Example:
        >>> name_text(summary_row, set())
        '▸ Airbnb'
    """
    if is_summary(row):
        mark = EXPANDED_MARK if group_key(row) in expanded else COLLAPSED_MARK
        return mark + row.name
    if row.group_id is not None:
        return CHILD_INDENT + row.name
    return row.name


def row_texts(row: InstallmentRow, expanded: set[GroupKey]) -> tuple[str, ...]:
    """The ordered column strings of one table row (same order as the headers)."""
    return (
        name_text(row, expanded),
        row.installment_label,
        row.amount_display,
        row.due_date_display,
        row.payment_method_label,
        row.category_label,
        row.person_label,  # Pessoa: a part names its holder, a summary all of them
        row.status,
    )
