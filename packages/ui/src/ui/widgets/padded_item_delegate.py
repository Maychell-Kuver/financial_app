"""PaddedItemDelegate — table cells that ask for a little extra width."""

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QSize
from PySide6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem

# Pixels added to every cell's width. Columns use ResizeToContents, so without
# this a long text touches the next column's text (e.g. "Casamento" next to
# "Maychell; Vitória"). Change it here to widen or tighten the gap.
CELL_EXTRA_WIDTH: int = 24


class PaddedItemDelegate(QStyledItemDelegate):
    """Paints like the default delegate but reports a wider size hint.

    Because the extra width comes from the size hint, a content-sized column
    grows by it, keeping a minimum gap after the longest text.

    Example:
        >>> table.setItemDelegate(PaddedItemDelegate(table))
    """

    def sizeHint(
        self,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> QSize:
        """The default size plus ``CELL_EXTRA_WIDTH`` of width."""
        size = super().sizeHint(option, index)
        return QSize(size.width() + CELL_EXTRA_WIDTH, size.height())
