"""DonutChart — a QtCharts donut with one colored segment per category."""

from PySide6.QtCharts import QChart, QChartView, QPieSeries
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from ui.dto import CategorySlice
from ui.widgets.chart_palette import color_for_index

_HOLE_SIZE = 0.5  # fraction of the radius left empty (0 would be a plain pie)


class DonutChart(QChartView):
    """Donut chart bound to a list of ``CategorySlice``.

    ``series`` is public so tests and the legend can inspect the segments.

    Example:
        >>> chart = DonutChart()
        >>> chart.set_slices([])
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        self.series = QPieSeries()
        self.series.setHoleSize(_HOLE_SIZE)
        chart = QChart()
        chart.addSeries(self.series)
        chart.legend().hide()  # the page shows its own legend with amounts
        super().__init__(chart, parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)

    def set_slices(self, slices: list[CategorySlice]) -> None:
        """Replace every segment with the given slices."""
        self.series.clear()
        for item in slices:
            segment = self.series.append(item.category_label, item.amount_cents)
            segment.setBrush(QColor(color_for_index(item.color_index)))
