"""Blue is reserved for the unused salary/Vale slices; categories never use it."""

import colorsys

from ui.dto import CategorySlice
from ui.widgets.chart_palette import (
    PALETTE_SIZE,
    SALARY_UNUSED_COLOR,
    VOUCHER_UNUSED_COLOR,
    color_for_index,
    color_of_slice,
)

_BLUE_HUE_RANGE = (180 / 360, 260 / 360)
_MIN_SATURATION = 0.25


def _hls(color: str) -> tuple[float, float, float]:
    red, green, blue = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(red, green, blue)


def _is_blue(color: str) -> bool:
    hue, _lightness, saturation = _hls(color)
    low, high = _BLUE_HUE_RANGE
    return low <= hue <= high and saturation >= _MIN_SATURATION


def test_no_category_color_is_blue() -> None:
    blues = [color_for_index(i) for i in range(PALETTE_SIZE) if _is_blue(color_for_index(i))]

    assert blues == []


def test_unused_colors_are_blue() -> None:
    assert _is_blue(SALARY_UNUSED_COLOR)
    assert _is_blue(VOUCHER_UNUSED_COLOR)


def test_vale_blue_is_darker_than_salary_blue() -> None:
    assert _hls(VOUCHER_UNUSED_COLOR)[1] < _hls(SALARY_UNUSED_COLOR)[1]


def _slice(color_index: int, color_hex: str | None) -> CategorySlice:
    return CategorySlice("X", 1, "R$ 0,01", "100,0%", color_index, color_hex)


def test_color_of_slice_prefers_explicit_color() -> None:
    assert color_of_slice(_slice(3, "#8ecae6")) == "#8ecae6"


def test_color_of_slice_falls_back_to_palette() -> None:
    assert color_of_slice(_slice(3, None)) == color_for_index(3)
