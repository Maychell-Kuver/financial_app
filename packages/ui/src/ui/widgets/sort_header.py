"""Table header that paints a sort arrow (and priority) inside its sections.

A header icon is not an option: Qt draws section icons at the style's small icon
size (about 16 px) whatever the pixmap size, so the arrow came out tiny. This
header paints the triangle itself, sized from the font, and widens the section
to make room. Header texts stay untouched (a test pins them).
Example: ``header.set_marks({3: SortMark(SortDirection.ASC, None)})``.
"""

from collections.abc import Mapping
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QPainter, QPolygonF
from PySide6.QtWidgets import QHeaderView, QWidget

from ui.expense_sort import SortDirection

_ARROW_HEIGHT_FACTOR = 0.45  # of the font height: readable, not louder than the text
_ARROW_WIDTH_FACTOR = 1.2  # of the arrow height


class SortMark(NamedTuple):
    """What a sorted column shows: direction, and priority when several sort."""

    direction: SortDirection
    priority: int | None


class SortHeaderView(QHeaderView):
    """Horizontal header with an optional ``SortMark`` per column."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._marks: dict[int, SortMark] = {}

    def mark_for(self, column: int) -> SortMark | None:
        """The mark shown on ``column``, or None."""
        return self._marks.get(column)

    def set_marks(self, marks: Mapping[int, SortMark]) -> None:
        """Replace every mark, re-measure the sections and repaint."""
        self._marks = dict(marks)
        self.resizeSections()
        self.viewport().update()

    def sectionSizeFromContents(self, logicalIndex: int) -> QSize:
        """Section size plus twice the mark room.

        The text stays centered in the whole section, so the room is reserved on
        both sides: the right half holds the mark, the left half keeps it balanced.
        """
        size = super().sectionSizeFromContents(logicalIndex)
        if logicalIndex not in self._marks:
            return size
        return QSize(size.width() + 2 * self._mark_width(), size.height())

    def paintSection(self, painter: QPainter, rect: QRect, logicalIndex: int) -> None:
        """Paint the section as usual, then its mark in the reserved right part."""
        super().paintSection(painter, rect, logicalIndex)
        mark = self._marks.get(logicalIndex)
        if mark is None:
            return
        width = self._mark_width()
        mark_rect = QRect(rect.right() - width + 1, rect.top(), width, rect.height())
        self._paint_mark(painter, mark_rect, mark)

    def _arrow_height(self) -> float:
        return self.fontMetrics().height() * _ARROW_HEIGHT_FACTOR

    def _mark_width(self) -> int:
        """Arrow, a gap and room for a one-digit priority."""
        arrow = self._arrow_height() * _ARROW_WIDTH_FACTOR
        return int(arrow + self.fontMetrics().horizontalAdvance("0") + 10)

    def _paint_mark(self, painter: QPainter, rect: QRect, mark: SortMark) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.palette().buttonText().color()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawPolygon(self._triangle(rect, mark.direction))
        if mark.priority is not None:
            painter.setPen(color)
            number = QRect(rect.right() - self.fontMetrics().horizontalAdvance("0") - 4,
                           rect.top(), rect.width(), rect.height())
            painter.drawText(number, Qt.AlignmentFlag.AlignVCenter, str(mark.priority))
        painter.restore()

    def _triangle(self, rect: QRect, direction: SortDirection) -> QPolygonF:
        """Up triangle for ascending, down triangle for descending."""
        height = self._arrow_height()
        width = height * _ARROW_WIDTH_FACTOR
        left = rect.left() + 4.0
        top = rect.top() + (rect.height() - height) / 2
        bottom = top + height
        middle = left + width / 2
        if direction is SortDirection.ASC:
            points = [QPointF(left, bottom), QPointF(left + width, bottom), QPointF(middle, top)]
        else:
            points = [QPointF(left, top), QPointF(left + width, top), QPointF(middle, bottom)]
        return QPolygonF(points)
