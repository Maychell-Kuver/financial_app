"""DonutChart honors an explicit slice color (the unused salary/Vale blues)."""

from ui.dto import CategorySlice
from ui.widgets.chart_palette import SALARY_UNUSED_COLOR, VOUCHER_UNUSED_COLOR, color_for_index
from ui.widgets.donut_chart import DonutChart


def test_explicit_color_wins_over_palette_index(qt_app: object) -> None:
    chart = DonutChart()

    chart.set_slices(
        [
            CategorySlice("Mercado", 1_000, "R$ 10,00", "10,0%", 2, None),
            CategorySlice("Parte do Salário não usada", 9_000, "R$ 90,00", "90,0%", 0, SALARY_UNUSED_COLOR),
            CategorySlice("Parte do vale Alelo não usada", 500, "R$ 5,00", "0,0%", 0, VOUCHER_UNUSED_COLOR),
        ]
    )

    colors = [s.brush().color().name() for s in chart.series.slices()]
    assert colors == [color_for_index(2), SALARY_UNUSED_COLOR, VOUCHER_UNUSED_COLOR]
