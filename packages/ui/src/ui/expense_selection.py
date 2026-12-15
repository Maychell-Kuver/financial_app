"""Which installments the selected table rows stand for (pure logic, no Qt).

A plain row or an expanded rateio part stands for its own installment. A rateio
summary stands for every part under it: paying the summary means everybody
paid, while a single part can still be paid alone from its own row.
"""

from collections.abc import Iterable

from ui.dto import InstallmentRow
from ui.expense_grouping import is_summary


def row_installment_ids(row: InstallmentRow) -> tuple[int, ...]:
    """The installment ids a table row stands for; () when it has none.

    Example:
        >>> row_installment_ids(summary_of_parts_1_and_2)
        (1, 2)
    """
    rows = row.parts if is_summary(row) else (row,)
    return tuple(r.installment_id for r in rows if r.installment_id is not None)


def unique_installment_ids(groups: Iterable[tuple[int, ...]]) -> list[int]:
    """Flatten the per-row ids keeping the first occurrence of each.

    A summary and one of its expanded parts can be selected together; the part
    must not be paid twice.

    Example:
        >>> unique_installment_ids([(1, 2), (2,), (5,)])
        [1, 2, 5]
    """
    return list(dict.fromkeys(i for group in groups for i in group))
