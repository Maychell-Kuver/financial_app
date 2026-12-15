"""The per-debtor table as a dropdown: debtor > the expenses it owes (no widgets).

Same idea as ``ui.legend_tree``: a set of open keys plus a pure ``flatten`` that
lists what to show. A debtor with expenses carries a mark (▸ closed, ▾ open) and
is followed by its indented expenses when open. The totals row is bold and never
opens; expense rows have no key, so a click on them is ignored.
"""

from dataclasses import dataclass

from ui.viewmodels.debtor_report import DebtorExpenseRow, DebtorReport, DebtorRow
from ui.disclosure import CHILD_INDENT, COLLAPSED_MARK, EXPANDED_MARK

DebtorKey = tuple[str, int]  # ("debtor", debtor_id)


@dataclass(frozen=True)
class DebtorTableRow:
    """One table row: its four cell texts; ``key`` is None when it cannot be opened."""

    key: DebtorKey | None
    texts: tuple[str, str, str, str]
    bold: bool = False


def _expense_row(expense: DebtorExpenseRow) -> DebtorTableRow:
    """An expense listed under its debtor: indented, never openable."""
    texts = (
        CHILD_INDENT + expense.label,
        expense.total_display,
        expense.paid_display,
        expense.open_display,
    )
    return DebtorTableRow(None, texts)


def _debtor_rows(row: DebtorRow, expanded: set[DebtorKey]) -> list[DebtorTableRow]:
    """A debtor row, followed by its expenses when it is open."""
    amounts = (row.total_display, row.paid_display, row.open_display)
    if row.debtor_id is None or not row.expenses:
        return [DebtorTableRow(None, (row.debtor_name, *amounts))]
    key: DebtorKey = ("debtor", row.debtor_id)
    mark = EXPANDED_MARK if key in expanded else COLLAPSED_MARK
    rows = [DebtorTableRow(key, (mark + row.debtor_name, *amounts))]
    if key in expanded:
        rows.extend(_expense_row(expense) for expense in row.expenses)
    return rows


def flatten_debtors(report: DebtorReport, expanded: set[DebtorKey]) -> list[DebtorTableRow]:
    """The rows to display: each open debtor followed by its expenses, then the totals.

    Example:
        >>> [r.texts[0] for r in flatten_debtors(report, {("debtor", 2)})]
        ['▾ Bruno', '      b1', 'Total']
    """
    shown: list[DebtorTableRow] = []
    for row in report.rows:
        shown.extend(_debtor_rows(row, expanded))
    totals = report.totals
    if totals is not None:
        texts = (totals.debtor_name, totals.total_display, totals.paid_display, totals.open_display)
        shown.append(DebtorTableRow(None, texts, bold=True))
    return shown
