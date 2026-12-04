"""ReportsPage — the "Relatórios" tab: owner spending per category as a donut.

Has its own ``MonthSelector`` (starting on the current month), a ``DonutChart``
and a legend table (category, amount, percent). Without spending in the month
it shows "Sem gastos no período" instead of the chart. Reads through
``CategorySpendingViewModel`` in a short-lived session per reload.
"""

from sqlalchemy.orm import Session, sessionmaker

from ui.dto import CategorySlice
from ui.viewmodels.category_spending import CategorySpendingViewModel
from ui.viewmodels.references import ReferenceDataViewModel
from ui.widgets.chart_palette import color_for_index
from ui.widgets.donut_chart import DonutChart
from ui.widgets.month_selector import MonthSelector

from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

EMPTY_MESSAGE = "Sem gastos no período"
_LEGEND_HEADERS = ("Categoria", "Valor", "%")
_SWATCH_SIZE = 14


def _color_icon(color_index: int) -> QIcon:
    """A small square icon in the category's chart color."""
    pixmap = QPixmap(_SWATCH_SIZE, _SWATCH_SIZE)
    pixmap.fill(QColor(color_for_index(color_index)))
    return QIcon(pixmap)


class ReportsPage(QWidget):
    """Donut chart of the selected month's spending per category.

    Example:
        >>> page = ReportsPage(session_factory)
        >>> page.reload()
    """

    def __init__(
        self, session_factory: sessionmaker[Session], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        self.selector = MonthSelector(self)
        self.chart = DonutChart(self)
        self.legend = self._build_legend()
        self.empty_label = QLabel(EMPTY_MESSAGE, self)
        self._build_layout()
        self.selector.period_changed.connect(self._reload_period)
        self.reload()

    def _build_legend(self) -> QTableWidget:
        """Create the read-only legend table."""
        table = QTableWidget(0, len(_LEGEND_HEADERS), self)
        table.setHorizontalHeaderLabels(list(_LEGEND_HEADERS))
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        return table

    def _build_layout(self) -> None:
        """Selector on top; chart beside the legend; empty message in place."""
        body = QHBoxLayout()
        body.addWidget(self.chart, 3)
        body.addWidget(self.legend, 2)
        layout = QVBoxLayout(self)
        layout.addWidget(self.selector)
        layout.addLayout(body)
        layout.addWidget(self.empty_label)

    def _reload_period(self, year: int, month: int) -> None:
        """Slot for ``period_changed``: reload for the announced period."""
        self._show(self._slices_for_period(year, month))

    def reload(self) -> None:
        """Re-read the selected period (e.g. after new expenses were saved)."""
        self._reload_period(
            self.selector.selected_year(), self.selector.selected_month()
        )

    def _slices_for_period(self, year: int, month: int) -> list[CategorySlice]:
        """Read the slices in a short-lived read session."""
        session = self._session_factory()
        try:
            refs = ReferenceDataViewModel(session).categories()
            names = {ref.id: ref.name for ref in refs}
            return CategorySpendingViewModel(session, names).slices_for_period(
                year, month
            )
        finally:
            session.close()

    def _show(self, slices: list[CategorySlice]) -> None:
        """Fill chart and legend, or show the empty message when no data."""
        has_data = bool(slices)
        self.chart.set_slices(slices)
        self._fill_legend(slices)
        self.chart.setVisible(has_data)
        self.legend.setVisible(has_data)
        self.empty_label.setVisible(not has_data)

    def _fill_legend(self, slices: list[CategorySlice]) -> None:
        """Replace the legend rows with one row per slice."""
        self.legend.setRowCount(len(slices))
        for row, item in enumerate(slices):
            label = QTableWidgetItem(_color_icon(item.color_index), item.category_label)
            self.legend.setItem(row, 0, label)
            self.legend.setItem(row, 1, QTableWidgetItem(item.amount_display))
            self.legend.setItem(row, 2, QTableWidgetItem(item.percent_display))
