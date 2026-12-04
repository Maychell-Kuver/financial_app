"""ReportsPage — the "Relatórios" tab: spending per category as a donut.

Has its own ``MonthSelector`` (starting on the current month), a ``DonutChart``
and a legend table (category, amount, percent). Besides the categories the
donut shows the unused part of the family salary and of the Vale (blue
slices). A checkbox decides whether bills with a debtor count as spent in
that calculation; an overspend shows a warning. Without any slice it shows
"Sem gastos no período". Reads through ``MonthReportViewModel`` in a
short-lived session per reload.
"""

from sqlalchemy.orm import Session, sessionmaker

from ui.dto import CategorySlice
from ui.viewmodels.month_report import MonthReport, MonthReportViewModel
from ui.viewmodels.references import ReferenceDataViewModel
from ui.widgets.chart_palette import color_of_slice
from ui.widgets.donut_chart import DonutChart
from ui.widgets.month_selector import MonthSelector

from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

EMPTY_MESSAGE = "Sem gastos no período"
DEBTORS_CHECK_TEXT = "Considerar o que devem no cálculo de dinheiro/vale não usado?"
_LEGEND_HEADERS = ("Categoria", "Valor", "%")
_SWATCH_SIZE = 14
_WARNING_STYLE = "color: #c0392b; font-weight: bold;"


def _color_icon(color: str) -> QIcon:
    """A small square icon in the slice's chart color."""
    pixmap = QPixmap(_SWATCH_SIZE, _SWATCH_SIZE)
    pixmap.fill(QColor(color))
    return QIcon(pixmap)


class ReportsPage(QWidget):
    """Donut chart of the selected month's spending and unused budget.

    Example:
        >>> page = ReportsPage(session_factory)
        >>> page.consider_debtors_check.setChecked(True)  # reloads
    """

    def __init__(
        self, session_factory: sessionmaker[Session], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._session_factory = session_factory
        self.selector = MonthSelector(self)
        self.consider_debtors_check = QCheckBox(DEBTORS_CHECK_TEXT, self)
        self.warning_label = self._build_warning_label()
        self.chart = DonutChart(self)
        self.legend = self._build_legend()
        self.empty_label = QLabel(EMPTY_MESSAGE, self)
        self._build_layout()
        self.selector.period_changed.connect(self._reload_period)
        self.consider_debtors_check.toggled.connect(self.reload)
        self.reload()

    def _build_warning_label(self) -> QLabel:
        """Create the (initially hidden) overspend warning label."""
        label = QLabel("", self)
        label.setStyleSheet(_WARNING_STYLE)
        label.setVisible(False)
        return label

    def _build_legend(self) -> QTableWidget:
        """Create the read-only legend table."""
        table = QTableWidget(0, len(_LEGEND_HEADERS), self)
        table.setHorizontalHeaderLabels(list(_LEGEND_HEADERS))
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        return table

    def _build_layout(self) -> None:
        """Selector and checkbox on top; chart beside the legend; messages below."""
        body = QHBoxLayout()
        body.addWidget(self.chart, 3)
        body.addWidget(self.legend, 2)
        layout = QVBoxLayout(self)
        layout.addWidget(self.selector)
        layout.addWidget(self.consider_debtors_check)
        layout.addWidget(self.warning_label)
        layout.addLayout(body)
        layout.addWidget(self.empty_label)

    def _reload_period(self, year: int, month: int) -> None:
        """Slot for ``period_changed``: reload for the announced period."""
        self._show(self._report_for_period(year, month))

    def reload(self) -> None:
        """Re-read the selected period (e.g. after new expenses were saved)."""
        self._reload_period(
            self.selector.selected_year(), self.selector.selected_month()
        )

    def _report_for_period(self, year: int, month: int) -> MonthReport:
        """Read the report in a short-lived read session."""
        include_debtors = self.consider_debtors_check.isChecked()
        session = self._session_factory()
        try:
            refs = ReferenceDataViewModel(session).categories()
            names = {ref.id: ref.name for ref in refs}
            return MonthReportViewModel(session, names).report_for_period(
                year, month, include_debtors
            )
        finally:
            session.close()

    def _show(self, report: MonthReport) -> None:
        """Fill chart, legend and warning, or the empty message when no data."""
        has_data = bool(report.slices)
        self.chart.set_slices(report.slices)
        self._fill_legend(report.slices)
        self.chart.setVisible(has_data)
        self.legend.setVisible(has_data)
        self.empty_label.setVisible(not has_data)
        self.warning_label.setText("\n".join(report.warnings))
        self.warning_label.setVisible(bool(report.warnings))

    def _fill_legend(self, slices: list[CategorySlice]) -> None:
        """Replace the legend rows with one row per slice."""
        self.legend.setRowCount(len(slices))
        for row, item in enumerate(slices):
            label = QTableWidgetItem(_color_icon(color_of_slice(item)), item.category_label)
            self.legend.setItem(row, 0, label)
            self.legend.setItem(row, 1, QTableWidgetItem(item.amount_display))
            self.legend.setItem(row, 2, QTableWidgetItem(item.percent_display))
