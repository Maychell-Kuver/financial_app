"""chart_palette: deterministic, distinct colors per category index."""

import re

from ui.widgets.chart_palette import PALETTE_SIZE, color_for_index


def test_first_colors_are_distinct() -> None:
    colors = [color_for_index(i) for i in range(PALETTE_SIZE)]

    assert len(set(colors)) == PALETTE_SIZE


def test_palette_has_enough_colors_for_typical_categories() -> None:
    assert PALETTE_SIZE >= 10


def test_same_index_gives_same_color() -> None:
    assert color_for_index(3) == color_for_index(3)


def test_colors_are_hex_rgb() -> None:
    assert re.fullmatch(r"#[0-9a-f]{6}", color_for_index(0))


def test_index_beyond_palette_wraps_around() -> None:
    assert color_for_index(PALETTE_SIZE) == color_for_index(0)
    assert color_for_index(PALETTE_SIZE + 2) == color_for_index(2)
