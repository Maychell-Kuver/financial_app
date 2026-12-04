"""DebtorTable — read-only table of what each debtor owes in the month."""

from ui.viewmodels.debtor_report import DebtorReport, DebtorRow

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

DEBTOR_HEADERS = ("Devedor", "Total", "Pago", "Em aberto")


class DebtorTable(QTableWidget):
    """Debtor, Total, Pago, Em aberto; the last row (totals) is bold.

    Example:
        >>> table = DebtorTable()
        >>> table.show_report(report)  # one row per debtor plus the totals row
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(0, len(DEBTOR_HEADERS), parent)
        self.setHorizontalHeaderLabels(list(DEBTOR_HEADERS))
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

    def show_report(self, report: DebtorReport) -> None:
        """Replace the rows with the report's debtors and its totals row."""
        rows = list(report.rows)
        if report.totals is not None:
            rows.append(report.totals)
        self.setRowCount(len(rows))
        for index, row in enumerate(rows):
            self._fill_row(index, row, bold=row is report.totals)

    def _fill_row(self, index: int, row: DebtorRow, bold: bool) -> None:
        """Write one row's four cells, bold for the totals row."""
        texts = (row.debtor_name, row.total_display, row.paid_display, row.open_display)
        for column, text in enumerate(texts):
            item = QTableWidgetItem(text)
            if bold:
                font = QFont(item.font())
                font.setBold(True)
                item.setFont(font)
            self.setItem(index, column, item)
