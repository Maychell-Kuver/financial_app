"""The rateio participant list: checkable people in two columns, sized to fit.

It stays a ``QListWidget`` so callers keep using ``item(row)``, ``count()`` and
``itemChanged``; only the layout changes. Items flow left to right and wrap,
each grid cell taking half of the viewport width, and the widget's height is
fitted to the number of rows (up to ``RATEIO_MAX_VISIBLE_ROWS``, then it scrolls).
"""

from math import ceil

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QListView, QListWidget, QWidget

RATEIO_COLUMNS: int = 2
RATEIO_MAX_VISIBLE_ROWS: int = 8  # 16 people before the list scrolls


def rateio_list_height(count: int, row_height: int, columns: int, max_rows: int) -> int:
    """Content height for ``count`` people laid out ``columns`` per row, capped.

    Example:
        >>> rateio_list_height(3, 30, columns=2, max_rows=8)
        60
    """
    rows = min(ceil(count / columns), max_rows)
    return rows * row_height


class RateioParticipantList(QListWidget):
    """Checkable participant list in ``RATEIO_COLUMNS`` columns.

    Example:
        >>> people = RateioParticipantList(parent)
        >>> people.fit_height_to_people()  # after adding the items
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setUniformItemSizes(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Keep each grid cell at half of the new viewport width."""
        super().resizeEvent(event)
        self._update_grid()

    def fit_height_to_people(self) -> None:
        """Fix the height to the rows the current items need (capped)."""
        self._update_grid()
        content = rateio_list_height(
            self.count(), self._row_height(), RATEIO_COLUMNS, RATEIO_MAX_VISIBLE_ROWS
        )
        self.setFixedHeight(content + 2 * self.frameWidth())

    def _row_height(self) -> int:
        """Height of one person row; the font height while the list is empty."""
        if self.count() == 0:
            return self.fontMetrics().height()
        return self.sizeHintForRow(0)

    def _update_grid(self) -> None:
        """Size the grid cells so exactly ``RATEIO_COLUMNS`` fit per row.

        One pixel is spared because QListView wraps once ``x + cell`` passes the
        viewport's ``right()``, which is ``width() - 1``.
        """
        usable = self.viewport().width() - 1
        width = max(1, usable // RATEIO_COLUMNS)
        self.setGridSize(QSize(width, self._row_height()))
