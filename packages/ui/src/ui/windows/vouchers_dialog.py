"""VouchersDialog — list and manage Vales (voucher cards).

The view holds no business rules: listing, deleting and saving go through
``VoucherManagementViewModel``.
"""

from collections.abc import Callable
from datetime import date

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.orm import Session, sessionmaker

from ui.appearance import apply_row_stripes
from ui.dto import VoucherRow
from ui.formatting import centavos_to_reais_str
from ui.sorting import sorted_alphabetically
from ui.viewmodels.voucher_management import VoucherLoadError, VoucherManagementViewModel
from ui.windows._card_style import apply_minimum_font
from ui.windows._table_fit import fit_dialog_to_table, install_table_fit
from ui.windows.voucher_form_dialog import VoucherFormDialog

_HEADERS: list[str] = ["Apelido", "Dono", "Recarga", "Dia da recarga"]
_NO_TERM_TEXT = "—"


def _row_texts(row: VoucherRow) -> list[str]:
    """Cell texts of one row; dashes while no recharge term has started."""
    amount = _NO_TERM_TEXT
    if row.amount_centavos is not None:
        amount = centavos_to_reais_str(row.amount_centavos)
    day = _NO_TERM_TEXT if row.recharge_day is None else str(row.recharge_day)
    return [row.nickname, row.owner_name, amount, day]


class VouchersDialog(QDialog):
    """Table of Vales with New / Edit / Delete / Close actions.

    Example:
        >>> VouchersDialog(session_factory).new_button.text()
        'Novo vale'
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        parent: QWidget | None = None,
        today: Callable[[], date] = date.today,
    ) -> None:
        """Build the widgets, wire the signals and load the Vales."""
        super().__init__(parent)
        self._viewmodel = VoucherManagementViewModel(session_factory, today=today)
        self._rows: list[VoucherRow] = []
        self.setWindowTitle("Vales")
        self._build_widgets()
        self._build_layout()
        self._connect_signals()
        apply_minimum_font(self)
        self.reload()

    def _build_widgets(self) -> None:
        """Create the table, the action buttons and the status label."""
        self.table = QTableWidget(0, len(_HEADERS))
        self.table.setHorizontalHeaderLabels(_HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        apply_row_stripes(self.table)  # same odd/even stripes as the Gastos table
        install_table_fit(self, self.table)
        self.new_button = QPushButton("Novo vale")
        self.edit_button = QPushButton("Editar")
        self.delete_button = QPushButton("Excluir")
        self.close_button = QPushButton("Fechar")
        self.status_label = QLabel("")

    def _build_layout(self) -> None:
        """Place the table, the status label and the button row."""
        buttons = QHBoxLayout()
        for button in (
            self.new_button,
            self.edit_button,
            self.delete_button,
            self.close_button,
        ):
            buttons.addWidget(button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addWidget(self.status_label)
        layout.addLayout(buttons)

    def _connect_signals(self) -> None:
        """Wire buttons and selection changes to their handlers."""
        self.new_button.clicked.connect(lambda: self._open_form(None))
        self.edit_button.clicked.connect(self._on_edit)
        self.delete_button.clicked.connect(self._on_delete)
        self.close_button.clicked.connect(self.reject)
        self.table.itemSelectionChanged.connect(self._update_action_buttons)

    def reload(self) -> None:
        """Re-read the Vales; on failure show the message and keep the table.

        Example:
            >>> dialog.reload()  # table mirrors list_vouchers(), status cleared
        """
        try:
            rows = self._viewmodel.list_vouchers()
        except VoucherLoadError as exc:
            self.status_label.setText(str(exc))
            return
        self.status_label.setText("")
        rows = sorted_alphabetically(rows, label=lambda row: row.nickname)
        self._fill_table(rows)
        fit_dialog_to_table(self, self.table)
        self._rows = rows
        self._update_action_buttons()

    def _fill_table(self, rows: list[VoucherRow]) -> None:
        """Replace the table content (this also clears the selection)."""
        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            for column, value in enumerate(_row_texts(row)):
                self.table.setItem(index, column, QTableWidgetItem(value))

    def selected_voucher(self) -> VoucherRow | None:
        """Return the selected Vale row, or None without selection.

        Example:
            >>> dialog.table.selectRow(0); dialog.selected_voucher().nickname
            'Alelo'
        """
        indexes = self.table.selectionModel().selectedRows()
        if not indexes:
            return None
        position = indexes[0].row()
        return self._rows[position] if position < len(self._rows) else None

    def _update_action_buttons(self) -> None:
        """Enable Edit/Delete only when a Vale is selected."""
        has_selection = self.selected_voucher() is not None
        self.edit_button.setEnabled(has_selection)
        self.delete_button.setEnabled(has_selection)

    def _confirm_delete(self, nickname: str) -> bool:
        """Ask for confirmation; closing the box counts as refusal."""
        box = QMessageBox(self)
        box.setWindowTitle("Excluir vale")
        box.setText(f"Excluir o vale '{nickname}'?")
        confirm = box.addButton("Confirmar", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.setFont(self.font())
        box.exec()
        return box.clickedButton() is confirm

    def _on_delete(self) -> None:
        """Delete the selected Vale after confirmation; reload or show why not."""
        voucher = self.selected_voucher()
        if voucher is None or not self._confirm_delete(voucher.nickname):
            return
        result = self._viewmodel.delete(voucher.id)
        if result.ok:
            self.reload()
            return
        self.status_label.setText(result.message or "")

    def _on_edit(self) -> None:
        """Open the form for the selected Vale."""
        voucher = self.selected_voucher()
        if voucher is not None:
            self._open_form(voucher)

    def _open_form(self, voucher: VoucherRow | None) -> None:
        """Run the Vale form modally and reload when it was accepted."""
        form = VoucherFormDialog(self._viewmodel, voucher, parent=self)
        if form.exec() == QDialog.DialogCode.Accepted:
            self.reload()
