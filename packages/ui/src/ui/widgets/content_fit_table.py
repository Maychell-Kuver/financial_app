"""ContentFitTable — a read-only-friendly table whose columns fit their text."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QResizeEvent, QShowEvent
from PySide6.QtWidgets import QHeaderView, QTableWidget, QWidget

from ui.appearance import apply_row_stripes


def shrunk_widths(natural: list[int], available: int) -> list[int]:
    """Scale ``natural`` column widths down so their sum fits ``available``.

    Widths that already fit are returned unchanged; otherwise each one is
    scaled by the same ratio (rounded down, so the sum never exceeds
    ``available``).

    Example:
        >>> shrunk_widths([300, 100], available=200)
        [150, 50]
    """
    total = sum(natural)
    if total <= available:
        return list(natural)
    return [width * available // total for width in natural]


class ContentFitTable(QTableWidget):
    """Columns as wide as their longest text (header included), never scrolling.

    The last column does not stretch. When the texts need more than the
    viewport, every column shrinks proportionally and the text is elided with
    "…" (no horizontal scrollbar).

    Example:
        >>> table = ContentFitTable(0, 3)
        >>> table.fit_columns()  # call again after filling the rows
    """

    def __init__(self, rows: int, columns: int, parent: QWidget | None = None) -> None:
        super().__init__(rows, columns, parent)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.horizontalHeader().setStretchLastSection(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        apply_row_stripes(self)  # same odd/even stripes as the Gastos table

    def fit_columns(self) -> None:
        """Size every column to its content, shrinking to fit the viewport."""
        self.resizeColumnsToContents()
        natural = [self.columnWidth(c) for c in range(self.columnCount())]
        # A hidden table's viewport keeps a stale width; shrink only once shown
        # (showEvent / resizeEvent refit with the real width).
        if not self.isVisible():
            return
        widths = shrunk_widths(natural, self.viewport().width())
        for column, width in enumerate(widths):
            self.setColumnWidth(column, width)

    def showEvent(self, event: QShowEvent) -> None:
        """Refit when shown: only now the viewport has its real width."""
        super().showEvent(event)
        self.fit_columns()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Refit the columns whenever the available width changes."""
        super().resizeEvent(event)
        self.fit_columns()
