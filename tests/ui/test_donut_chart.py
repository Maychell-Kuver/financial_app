"""Headless Qt tests for ui.widgets.donut_chart.DonutChart (QtCharts)."""

from ui.dto import CategorySlice
from ui.widgets.chart_palette import color_for_index
from ui.widgets.donut_chart import DonutChart


def _slice(label: str, cents: int, color_index: int) -> CategorySlice:
    return CategorySlice(
        category_label=label,
        amount_cents=cents,
        amount_display=f"R$ {cents / 100:.2f}",
        percent_display="0,0%",
        color_index=color_index,
    )


def test_series_is_a_donut(qt_app: object) -> None:
    chart = DonutChart()

    assert 0.0 < chart.series.holeSize() < 1.0


def test_one_pie_slice_per_category(qt_app: object) -> None:
    chart = DonutChart()

    chart.set_slices([_slice("Mercado", 9_000, 0), _slice("Lazer", 1_000, 1)])

    pie = chart.series.slices()
    assert [s.label() for s in pie] == ["Mercado", "Lazer"]
    assert [s.value() for s in pie] == [9_000, 1_000]


def test_each_slice_uses_its_palette_color(qt_app: object) -> None:
    chart = DonutChart()

    chart.set_slices([_slice("Mercado", 9_000, 4), _slice("Lazer", 1_000, 7)])

    colors = [s.brush().color().name() for s in chart.series.slices()]
    assert colors == [color_for_index(4), color_for_index(7)]


def test_empty_list_clears_previous_slices(qt_app: object) -> None:
    chart = DonutChart()
    chart.set_slices([_slice("Mercado", 9_000, 0)])

    chart.set_slices([])

    assert chart.series.slices() == []


def test_set_slices_replaces_instead_of_appending(qt_app: object) -> None:
    chart = DonutChart()
    chart.set_slices([_slice("Mercado", 9_000, 0)])

    chart.set_slices([_slice("Lazer", 1_000, 1)])

    assert [s.label() for s in chart.series.slices()] == ["Lazer"]
