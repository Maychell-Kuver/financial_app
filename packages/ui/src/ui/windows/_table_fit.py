"""Size a table dialog to its columns and rows, never past the screen.

Shared by every dialog built around a QTableWidget (Cartões, Categorias,
Pessoas, Vales), so they all open showing their whole table when it fits.
"""

from PySide6.QtCore import QEvent, QObject, QSize
from PySide6.QtWidgets import QAbstractScrollArea, QDialog, QTableWidget


class _RefitOnShow(QObject):
    """Refit the dialog when it appears: only then is the window frame known."""

    def __init__(self, dialog: QDialog, table: QTableWidget) -> None:
        super().__init__(dialog)
        self._table = table

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Show and isinstance(watched, QDialog):
            fit_dialog_to_table(watched, self._table)
        return False


def install_table_fit(dialog: QDialog, table: QTableWidget) -> None:
    """Let ``table`` drive the size of ``dialog`` (call once, when building it).

    The table's size hint then covers every row, and the dialog is refitted
    when shown. Call ``fit_dialog_to_table`` again after refilling the rows.

    Example:
        >>> install_table_fit(dialog, dialog.table)
    """
    table.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
    dialog.installEventFilter(_RefitOnShow(dialog, table))


def fit_dialog_to_table(dialog: QDialog, table: QTableWidget) -> None:
    """Size columns to their content and grow ``dialog`` to show the whole table.

    The current size only counts once the dialog is on screen: before that, a
    dialog with a parent starts at Qt's placeholder 100x30, which made it open
    with no visible rows. Never shrinks a size the user chose, and never goes
    past the available screen area (the table scrolls instead).

    Example:
        >>> fit_dialog_to_table(dialog, dialog.table)  # call after filling the rows
    """
    table.resizeColumnsToContents()
    wanted = QSize(
        max(dialog.sizeHint().width(), width_for_columns(dialog, table)),
        dialog.sizeHint().height(),
    )
    if dialog.isVisible():
        wanted = wanted.expandedTo(dialog.size())
    dialog.resize(wanted.boundedTo(screen_room(dialog)))
    if dialog.isVisible():
        _keep_on_screen(dialog)


def width_for_columns(dialog: QDialog, table: QTableWidget) -> int:
    """Dialog width that shows every column (the cached table hint lags behind).

    Example:
        >>> width_for_columns(dialog, dialog.table)
        904
    """
    margins = dialog.layout().contentsMargins()
    return (
        table.horizontalHeader().length()
        + table.verticalHeader().sizeHint().width()
        + 2 * table.frameWidth()
        + margins.left()
        + margins.right()
    )


def screen_room(dialog: QDialog) -> QSize:
    """Largest dialog size that keeps its window frame inside the screen.

    Example:
        >>> screen_room(dialog)  # 1920x1040 work area minus the frame
        PySide6.QtCore.QSize(1904, 1001)
    """
    frame = dialog.frameGeometry().size() - dialog.geometry().size()
    return dialog.screen().availableGeometry().size() - frame


def _keep_on_screen(dialog: QDialog) -> None:
    """Move the window back inside the work area if growing pushed it out."""
    available = dialog.screen().availableGeometry()
    frame = dialog.frameGeometry()
    x = max(available.left(), min(frame.left(), available.right() - frame.width() + 1))
    y = max(available.top(), min(frame.top(), available.bottom() - frame.height() + 1))
    if (x, y) != (frame.left(), frame.top()):
        dialog.move(x, y)
