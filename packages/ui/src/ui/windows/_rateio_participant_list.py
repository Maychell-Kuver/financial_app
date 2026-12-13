"""The rateio participant list: checkable people in two columns, sized to fit.

It stays a ``QListWidget`` so callers keep using ``item(row)``, ``count()`` and
``itemChanged``; only the layout changes. Items flow left to right and wrap,
each grid cell taking half of the usable width, and the widget's height is
fitted to the number of rows (up to ``RATEIO_MAX_VISIBLE_ROWS``, then it scrolls).
"""

from math import ceil

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QListView, QListWidget, QListWidgetItem, QStyle, QWidget

RATEIO_COLUMNS: int = 2
RATEIO_MAX_VISIBLE_ROWS: int = 8  # 16 people before the list scrolls

# Events after which the row height may have changed (bigger base font, theme).
_REFIT_EVENTS = (QEvent.Type.FontChange, QEvent.Type.StyleChange)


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

    No ``uniformItemSizes``: it cached the first item's size, so longer names
    were elided ("May..."). Cell width never depends on the viewport width,
    because that width shrinks when the scrollbar shows, which re-wrapped the
    items and hid the scrollbar again, flipping between 1 and 2 columns.

    Example:
        >>> people = RateioParticipantList(parent)
        >>> people.fit_height_to_people()  # after adding the items
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._state_at_press: Qt.CheckState | None = None
        self.itemPressed.connect(self._remember_state)
        self.itemClicked.connect(self._toggle_when_name_clicked)

    def _remember_state(self, item: QListWidgetItem) -> None:
        """Save the check state before Qt handles the click."""
        self._state_at_press = item.checkState()

    def _toggle_when_name_clicked(self, item: QListWidgetItem) -> None:
        """Make a click on the name toggle the person, like a click on the box.

        Qt already toggles clicks on the box itself before ``itemClicked``
        fires. So the item is toggled here only when its state did not change,
        which means the click landed on the name.
        """
        if item.checkState() != self._state_at_press:
            return
        checked = item.checkState() == Qt.CheckState.Checked
        item.setCheckState(Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Keep each grid cell at half of the new usable width."""
        super().resizeEvent(event)
        self.fit_height_to_people()

    def changeEvent(self, event: QEvent) -> None:
        """Refit when the font or style changes the row height."""
        super().changeEvent(event)
        if event.type() in _REFIT_EVENTS:
            self.fit_height_to_people()

    def fit_height_to_people(self) -> None:
        """Set the grid and fix the height to the rows the items need (capped).

        Both are only written when they change, so the resize they trigger
        computes the same values and stops there.
        """
        row_height = self._row_height()
        grid = QSize(self._cell_width(), row_height)
        if self.gridSize() != grid:
            self.setGridSize(grid)
        content = rateio_list_height(
            self.count(), row_height, RATEIO_COLUMNS, RATEIO_MAX_VISIBLE_ROWS
        )
        height = content + 2 * self.frameWidth()
        if self.height() != height or self.minimumHeight() != height:
            self.setFixedHeight(height)

    def _row_height(self) -> int:
        """Tallest person row; the font height while the list is empty."""
        if self.count() == 0:
            return self.fontMetrics().height()
        return max(self.sizeHintForRow(row) for row in range(self.count()))

    def _cell_width(self) -> int:
        """Half of the width left after the frame and a reserved scrollbar.

        One pixel is spared because QListView wraps once ``x + cell`` passes the
        viewport's ``right()``, which is ``width() - 1``.
        """
        scrollbar = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
        usable = self.width() - 2 * self.frameWidth() - scrollbar - 1
        return max(1, usable // RATEIO_COLUMNS)
