"""DebtorTable — read-only table of what each debtor owes in the month.

A click on a debtor opens the list of the expenses it owes (see ``ui.debtor_tree``).
"""

from ui.debtor_tree import DebtorKey, DebtorTableRow, flatten_debtors
from ui.viewmodels.debtor_report import DebtorReport
from ui.widgets.content_fit_table import ContentFitTable

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QAbstractItemView, QTableWidgetItem, QWidget

DEBTOR_HEADERS = ("Devedor", "Total", "Pago", "Em aberto")


class DebtorTable(ContentFitTable):
    """Debtor, Total, Pago, Em aberto; the last row (totals) is bold.

    Clicking a debtor opens or closes its expenses; the open debtors are kept
    across ``show_report`` calls so a reload or a month change does not close them.

    Example:
        >>> table = DebtorTable()
        >>> table.show_report(report)  # one row per debtor plus the totals row
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(0, len(DEBTOR_HEADERS), parent)
        self._report: DebtorReport | None = None
        self._expanded: set[DebtorKey] = set()
        self._table_rows: list[DebtorTableRow] = []
        self.setHorizontalHeaderLabels(list(DEBTOR_HEADERS))
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.cellClicked.connect(self._on_cell_clicked)

    def show_report(self, report: DebtorReport) -> None:
        """Replace the rows with the report's debtors (and open ones' expenses) and totals."""
        self._report = report
        self._table_rows = flatten_debtors(report, self._expanded)
        self.setRowCount(len(self._table_rows))
        for index, row in enumerate(self._table_rows):
            self._fill_row(index, row)
        self.fit_columns()

    def _on_cell_clicked(self, row: int, _column: int) -> None:
        """Open or close the clicked debtor; expenses and the totals row are ignored."""
        key = self._table_rows[row].key if row < len(self._table_rows) else None
        if key is None or self._report is None:
            return
        self._expanded.symmetric_difference_update({key})
        self.show_report(self._report)

    def _fill_row(self, index: int, row: DebtorTableRow) -> None:
        """Write one row's four cells, bold for the totals row."""
        for column, text in enumerate(row.texts):
            item = QTableWidgetItem(text)
            if row.bold:
                font = QFont(item.font())
                font.setBold(True)
                item.setFont(font)
            self.setItem(index, column, item)
