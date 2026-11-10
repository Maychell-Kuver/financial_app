"""Shared style for the card dialogs (card-management, Req 9.6)."""

from PySide6.QtWidgets import QDialog, QWidget

MINIMUM_FONT_POINT_SIZE: int = 12


def _with_minimum_size(widget: QWidget) -> None:
    """Raise the widget's own font to the minimum, keeping other attributes."""
    font = widget.font()
    if font.pointSize() < MINIMUM_FONT_POINT_SIZE:
        font.setPointSize(MINIMUM_FONT_POINT_SIZE)
        widget.setFont(font)


def apply_minimum_font(dialog: QDialog) -> None:
    """Set a font of at least 12pt on the dialog and every child widget.

    Children normally inherit the dialog font, but widgets that already
    resolved their own font are raised explicitly so none reports less.

    Example:
        >>> apply_minimum_font(dialog)  # dialog.font().pointSize() >= 12
    """
    _with_minimum_size(dialog)
    for child in dialog.findChildren(QWidget):
        _with_minimum_size(child)
