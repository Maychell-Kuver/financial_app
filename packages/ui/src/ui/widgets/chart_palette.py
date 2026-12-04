"""Deterministic, easy-to-tell-apart colors for chart segments.

Pure (no Qt): colors are '#rrggbb' strings so the viewmodel layer and tests can
use them without a QApplication.
"""

_PALETTE: tuple[str, ...] = (
    "#4e79a7",  # blue
    "#f28e2b",  # orange
    "#e15759",  # red
    "#76b7b2",  # teal
    "#59a14f",  # green
    "#edc948",  # yellow
    "#b07aa1",  # purple
    "#ff9da7",  # pink
    "#9c755f",  # brown
    "#bab0ac",  # gray
    "#1f3b73",  # navy
    "#8cd17d",  # light green
)

PALETTE_SIZE = len(_PALETTE)


def color_for_index(index: int) -> str:
    """Return the '#rrggbb' color for a category index, wrapping past the end.

    Example:
        >>> color_for_index(0) == color_for_index(PALETTE_SIZE)
        True
    """
    return _PALETTE[index % PALETTE_SIZE]
