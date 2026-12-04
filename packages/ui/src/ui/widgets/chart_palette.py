"""Deterministic, easy-to-tell-apart colors for chart segments.

Pure (no Qt): colors are '#rrggbb' strings so the viewmodel layer and tests can
use them without a QApplication. Blue is reserved for the "unused" slices
(salary and Vale), so the category palette contains no blue.
"""

from ui.dto import CategorySlice

_PALETTE: tuple[str, ...] = (
    "#f28e2b",  # orange
    "#e15759",  # red
    "#59a14f",  # green
    "#edc948",  # yellow
    "#b07aa1",  # purple
    "#ff9da7",  # pink
    "#9c755f",  # brown
    "#bab0ac",  # gray
    "#8cd17d",  # light green
    "#7b2d5f",  # dark magenta
    "#6b8e23",  # olive
    "#8a6d00",  # dark mustard
)

PALETTE_SIZE = len(_PALETTE)

SALARY_UNUSED_COLOR = "#8ecae6"  # light blue
VOUCHER_UNUSED_COLOR = "#1d4e89"  # darker blue


def color_for_index(index: int) -> str:
    """Return the '#rrggbb' color for a category index, wrapping past the end.

    Example:
        >>> color_for_index(0) == color_for_index(PALETTE_SIZE)
        True
    """
    return _PALETTE[index % PALETTE_SIZE]


def color_of_slice(item: CategorySlice) -> str:
    """Return the slice's explicit color when set, else its palette color.

    Example:
        >>> color_of_slice(CategorySlice("X", 1, "R$ 0,01", "100,0%", 0, "#8ecae6"))
        '#8ecae6'
    """
    return item.color_hex or color_for_index(item.color_index)
