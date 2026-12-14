"""The cell texts of one row of the expenses table, rateio rows included.

A rateio summary row carries a disclosure mark (▸ collapsed, ▾ expanded) before
its name; its parts, listed under it when expanded, are indented and show who
holds each part in the Devedor column (the owner's part too).
"""

from ui.dto import InstallmentRow
from ui.expense_grouping import GroupKey, group_key, is_summary

COLLAPSED_MARK = "▸ "
EXPANDED_MARK = "▾ "
CHILD_INDENT = "      "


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


def debtor_text(row: InstallmentRow) -> str:
    """The Devedor cell: a rateio part names its holder, even when it is the owner."""
    if row.group_id is not None and not is_summary(row):
        return row.participant_label
    return row.debtor_label


def row_texts(row: InstallmentRow, expanded: set[GroupKey]) -> tuple[str, ...]:
    """The ordered column strings of one table row (same order as the headers)."""
    return (
        name_text(row, expanded),
        row.installment_label,
        row.amount_display,
        row.due_date_display,
        row.payment_method_label,
        row.category_label,
        debtor_text(row),
        row.status,
    )
