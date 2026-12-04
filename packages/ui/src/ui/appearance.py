"""Global appearance settings: a bigger base font and the dialog minimum width.

The default Qt font is tiny on high-resolution screens, which made the windows
hard to use. The values live here as plain constants (user decision: no .env or
config file); change them here to resize the whole app.
"""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QTableWidget

BASE_FONT_POINT_SIZE: int = 14
EXPENSE_DIALOG_MIN_WIDTH: int = 520
_DARK_LIGHTNESS_LIMIT: int = 128  # QColor.lightness() runs 0-255
_DARK_ODD_ROW_LIGHTER_PERCENT: int = 125
_LIGHT_EVEN_ROW_DARKER_PERCENT: int = 107


def apply_base_font(app: QApplication) -> None:
    """Set the application font size to ``BASE_FONT_POINT_SIZE``.

    Only the size changes; the platform's font family is kept so the app still
    looks native. Call it before building any window so every widget inherits it.

    Example:
        >>> apply_base_font(QApplication([]))  # app.font().pointSize() == 14
    """
    font = app.font()
    font.setPointSize(BASE_FONT_POINT_SIZE)
    app.setFont(font)


def _stripe_colors(base: QColor) -> tuple[QColor, QColor]:
    """Return ``(odd_row, even_row)`` colors derived from the table base color.

    Odd rows (1, 3, 5...) must be the lighter ones. On a dark theme the base is
    lightened for them; on a light theme the even rows are darkened instead,
    because white cannot get any lighter.
    """
    if base.lightness() < _DARK_LIGHTNESS_LIMIT:
        return base.lighter(_DARK_ODD_ROW_LIGHTER_PERCENT), base
    return base, base.darker(_LIGHT_EVEN_ROW_DARKER_PERCENT)


def apply_row_stripes(table: QTableWidget) -> None:
    """Make odd rows (1, 3, 5...) lighter than even rows, for easier scanning.

    Qt paints row 1 with ``Base`` and row 2 with ``AlternateBase``, so ``Base``
    is set to the lighter shade. Only this table's palette changes.

    Example:
        >>> apply_row_stripes(table)  # table.alternatingRowColors() is True
    """
    palette = table.palette()
    odd_row, even_row = _stripe_colors(palette.color(QPalette.ColorRole.Base))
    palette.setColor(QPalette.ColorRole.Base, odd_row)
    palette.setColor(QPalette.ColorRole.AlternateBase, even_row)
    table.setPalette(palette)
    table.setAlternatingRowColors(True)
