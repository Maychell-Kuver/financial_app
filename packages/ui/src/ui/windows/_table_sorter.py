"""Header-click sorting of the expenses table: state, clicks and arrow marks.

Kept out of ``MainWindow`` so the window stays a thin view. The sorter owns the
``SortState``; on a header click it cycles that column, repaints the arrows and
asks the window to refresh (the window then calls ``sort`` on the filtered rows).
The table must use a ``SortHeaderView``, which paints the arrows.
"""

from collections.abc import Callable

from PySide6.QtWidgets import QTableWidget

from ui.dto import InstallmentRow
from ui.expense_sort import (
    COL_DUE_DATE,
    SortDirection,
    SortState,
    cycle_sort,
    sort_rows,
)
from ui.widgets.sort_header import SortHeaderView, SortMark


class TableSorter:
    """Ties a table's ``SortHeaderView`` clicks to a multi-column ``SortState``."""

    def __init__(self, table: QTableWidget, on_change: Callable[[], None]) -> None:
        header = table.horizontalHeader()
        if not isinstance(header, SortHeaderView):
            raise TypeError(
                f"table header must be a SortHeaderView, got {type(header).__name__}"
            )
        self._header = header
        self._on_change = on_change
        self.state: SortState = ()
        header.setSectionsClickable(True)
        header.sectionClicked.connect(self._on_section_clicked)
        self.refresh_indicators()

    def sort(self, rows: list[InstallmentRow]) -> list[InstallmentRow]:
        """The rows in the current order (due date ascending by default)."""
        return sort_rows(rows, self.state)

    def refresh_indicators(self) -> None:
        """Mark every sorted column.

        With no criterion chosen, Vencimento shows the default ▲ (no number).
        """
        self._header.set_marks(self._marks())

    def _marks(self) -> dict[int, SortMark]:
        if not self.state:
            return {COL_DUE_DATE: SortMark(SortDirection.ASC, None)}
        many = len(self.state) > 1
        return {
            criterion.column: SortMark(criterion.direction, position if many else None)
            for position, criterion in enumerate(self.state, start=1)
        }

    def _on_section_clicked(self, column: int) -> None:
        self.state = cycle_sort(self.state, column)
        self.refresh_indicators()
        self._on_change()
