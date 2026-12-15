"""ReportsPage — the "Relatórios" tab: spending per category as a donut.

Has its own ``MonthSelector`` (starting on the current month), a report-type tab
bar (category, the default, payment method or creditor), a ``DonutChart``
and a legend table (category or method, amount, percent). Besides the categories the
donut shows the unused part of the family salary and of the Vale (blue
slices). A checkbox decides whether bills with a debtor count as spent in
that calculation (debtor parts count only their open amount); an overspend shows a warning. Without any slice it shows
"Sem gastos no período". Reads through ``MonthReportViewModel`` in a
short-lived session per reload. Below the donut, the "Por devedor" table shows
each debtor's total / paid / open for the month (``DebtorReportViewModel``).
"""

from sqlalchemy.orm import Session, sessionmaker

from ui.dto import CategorySlice
from ui.legend_tree import LegendKey, LegendRow, flatten_legend
from ui.viewmodels.debtor_report import DebtorReport, DebtorReportViewModel
from ui.viewmodels.installment_payment import InstallmentPaymentViewModel
from ui.viewmodels.month_report import (
    MonthReport,
    MonthReportViewModel,
    ReportGrouping,
)
from ui.sorting import sorted_alphabetically
from ui.viewmodels.references import ReferenceDataViewModel
from ui.widgets.chart_palette import color_of_slice
from ui.widgets.content_fit_table import ContentFitTable
from ui.widgets.debtor_table import DebtorTable
from ui.widgets.donut_chart import DonutChart
from ui.widgets.month_selector import MonthSelector

from PySide6.QtCore import QDate
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QTabBar,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

EMPTY_MESSAGE = "Sem gastos no período"
DEBTOR_EMPTY_MESSAGE = "Sem devedores no período"
DEBTOR_TITLE_TEXT = "Por devedor"
PAY_DATE_LABEL_TEXT = "Data do pagamento"
MARK_PAID_TEXT = "Marcar paga"
DEBTORS_CHECK_TEXT = "Considerar o que devem no cálculo de dinheiro/vale não usado?"
_LEGEND_HEADERS = ("Categoria", "Valor", "%")
# (combo text, grouping, legend header of the first column); first is the default.
_GROUP_OPTIONS = (
    ("Categoria", ReportGrouping.CATEGORY, "Categoria"),
    ("Método de pagamento", ReportGrouping.PAYMENT_METHOD, "Método"),
    ("Quem devo (em aberto)", ReportGrouping.CREDITOR, "Credor"),
)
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
        # Open dropdowns of the legend; kept here so a reload does not close them.
        self._expanded: set[LegendKey] = set()
        self._slices: list[CategorySlice] = []
        self._legend_rows: list[LegendRow] = []
        self.selector = MonthSelector(self)
        self.group_tabs = self._build_group_tabs()
        self.consider_debtors_check = QCheckBox(DEBTORS_CHECK_TEXT, self)
        self.warning_label = self._build_warning_label()
        self.chart = DonutChart(self)
        self.legend = self._build_legend()
        self.empty_label = QLabel(EMPTY_MESSAGE, self)
        self.debtor_table = DebtorTable(self)
        self.debtor_empty_label = QLabel(DEBTOR_EMPTY_MESSAGE, self)
        self._attach_creditor_widgets()
        self._build_layout()
        self.selector.period_changed.connect(self._reload_period)
        self.legend.cellClicked.connect(self._on_legend_clicked)
        self.consider_debtors_check.toggled.connect(self.reload)
        self.group_tabs.currentChanged.connect(self._on_grouping_changed)
        self.mark_paid_button.clicked.connect(self._mark_selected_paid)
        self._apply_grouping_controls()
        self.reload()

    def _attach_creditor_widgets(self) -> None:
        """Create the pay controls of the creditor grouping (hidden in the others)."""
        self.pay_date_label = QLabel(PAY_DATE_LABEL_TEXT, self)
        self.pay_date_edit = QDateEdit(QDate.currentDate(), self)
        self.pay_date_edit.setCalendarPopup(True)
        self.pay_date_edit.setDisplayFormat("dd/MM/yyyy")
        # A QToolButton, not a QPushButton: test_no_bottom_button_bar_remains bans
        # push buttons in the window (the bottom button bar was removed).
        self.mark_paid_button = QToolButton(self)
        self.mark_paid_button.setText(MARK_PAID_TEXT)

    def _build_group_tabs(self) -> QTabBar:
        """Create the report-type tab bar, each tab keyed by its ``ReportGrouping``."""
        tabs = QTabBar(self)
        tabs.setExpanding(False)
        tabs.setDrawBase(False)
        options = sorted_alphabetically(_GROUP_OPTIONS, label=lambda option: option[0])
        for text, grouping, _header in options:
            tabs.setTabData(tabs.addTab(text), grouping)
        return tabs

    def _grouping(self) -> ReportGrouping:
        """The grouping currently chosen in the tab bar."""
        return self.group_tabs.tabData(self.group_tabs.currentIndex())

    def _on_grouping_changed(self) -> None:
        """Slot for the tab bar: relabel the legend's first column and reload."""
        # Looked up by grouping, not by position: the tabs are sorted A-Z.
        header = next(h for _, grouping, h in _GROUP_OPTIONS if grouping == self._grouping())
        self.legend.setHorizontalHeaderItem(0, QTableWidgetItem(header))
        self.legend.fit_columns()
        self._expanded.clear()  # open dropdowns belong to the previous grouping
        self._apply_grouping_controls()
        self.reload()

    def _apply_grouping_controls(self) -> None:
        """Pay controls and row selection exist only in the creditor grouping."""
        creditor = self._grouping() is ReportGrouping.CREDITOR
        for widget in (self.pay_date_label, self.pay_date_edit, self.mark_paid_button):
            widget.setVisible(creditor)
        mode = (
            QAbstractItemView.SelectionMode.SingleSelection
            if creditor
            else QAbstractItemView.SelectionMode.NoSelection
        )
        self.legend.setSelectionMode(mode)
        if creditor:
            self.legend.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)

    def _build_warning_label(self) -> QLabel:
        """Create the (initially hidden) overspend warning label."""
        label = QLabel("", self)
        label.setStyleSheet(_WARNING_STYLE)
        label.setVisible(False)
        return label

    def _build_legend(self) -> ContentFitTable:
        """Create the read-only legend table."""
        table = ContentFitTable(0, len(_LEGEND_HEADERS), self)
        table.setHorizontalHeaderLabels(list(_LEGEND_HEADERS))
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        return table

    def _build_layout(self) -> None:
        """Selector and checkbox on top; chart beside the legend; messages below."""
        body = QHBoxLayout()
        body.addWidget(self.chart, 3)
        body.addWidget(self.legend, 2)
        group_row = QHBoxLayout()
        group_row.addWidget(self.group_tabs)
        group_row.addStretch(1)
        layout = QVBoxLayout(self)
        layout.addWidget(self.selector)
        layout.addLayout(group_row)
        layout.addWidget(self.consider_debtors_check)
        layout.addWidget(self.warning_label)
        layout.addLayout(body, 3)
        layout.addWidget(self.empty_label)
        layout.addWidget(QLabel(DEBTOR_TITLE_TEXT, self))
        layout.addWidget(self.debtor_table, 2)
        layout.addWidget(self.debtor_empty_label)
        pay_row = QHBoxLayout()
        pay_row.addWidget(self.pay_date_label)
        pay_row.addWidget(self.pay_date_edit)
        pay_row.addWidget(self.mark_paid_button)
        pay_row.addStretch(1)
        layout.addLayout(pay_row)

    def _reload_period(self, year: int, month: int) -> None:
        """Slot for ``period_changed``: reload for the announced period."""
        self._show(self._report_for_period(year, month))
        self._show_debtors(self._debtor_report_for_period(year, month))

    def _selected_installment_id(self) -> int | None:
        """The installment of the selected legend row; None for any other row."""
        selected = self.legend.selectionModel().selectedRows()
        if not selected or selected[0].row() >= len(self._legend_rows):
            return None
        return self._legend_rows[selected[0].row()].installment_id

    def _mark_selected_paid(self) -> None:
        """Pay the selected installment on the chosen date; a creditor row is ignored."""
        installment_id = self._selected_installment_id()
        if installment_id is None:
            return
        paid_on = self.pay_date_edit.date().toPython()
        result = InstallmentPaymentViewModel(self._session_factory).mark_paid(
            installment_id, paid_on
        )
        if not result.ok:
            QMessageBox.warning(self, "Pagamento", result.message)
        self.reload()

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
            reference = ReferenceDataViewModel(session)
            names = {ref.id: ref.name for ref in reference.categories()}
            view_model = MonthReportViewModel(
                session, names, payment_methods=reference.payment_methods()
            )
            return view_model.report_for_period(
                year, month, include_debtors, self._grouping()
            )
        finally:
            session.close()

    def _debtor_report_for_period(self, year: int, month: int) -> DebtorReport:
        """Read the per-debtor report in its own short-lived read session."""
        session = self._session_factory()
        try:
            names = ReferenceDataViewModel(session).all_people_lookup()
            return DebtorReportViewModel(session, names).report_for_period(year, month)
        finally:
            session.close()

    def _show_debtors(self, report: DebtorReport) -> None:
        """Fill the debtor table, or show the empty message when no debtors."""
        has_rows = bool(report.rows)
        self.debtor_table.show_report(report)
        self.debtor_table.setVisible(has_rows)
        self.debtor_empty_label.setVisible(not has_rows)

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
        """Replace the legend rows: one per slice plus the open dropdown rows."""
        self._slices = slices
        self._legend_rows = flatten_legend(slices, self._expanded)
        self.legend.setRowCount(len(self._legend_rows))
        for row, entry in enumerate(self._legend_rows):
            self.legend.setItem(row, 0, self._label_item(entry))
            self.legend.setItem(row, 1, QTableWidgetItem(entry.amount_display))
            self.legend.setItem(row, 2, QTableWidgetItem(entry.percent_display))
        self.legend.fit_columns()

    @staticmethod
    def _label_item(entry: LegendRow) -> QTableWidgetItem:
        """The first cell: the color swatch only on a category row."""
        if entry.slice is None:
            return QTableWidgetItem(entry.label)
        return QTableWidgetItem(_color_icon(color_of_slice(entry.slice)), entry.label)

    def _on_legend_clicked(self, row: int, _column: int) -> None:
        """Slot for ``cellClicked``: open or close the row's dropdown, if any."""
        key = self._legend_rows[row].key if row < len(self._legend_rows) else None
        if key is None:
            return
        self._expanded.symmetric_difference_update({key})
        self._fill_legend(self._slices)
