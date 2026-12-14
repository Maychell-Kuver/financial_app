"""CardsDialog — list and manage cards (card-management Req 1, 5, 9).

The view holds no business rules: listing, deleting and saving go through
``CardManagementViewModel``.
"""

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
from ui.dto import CardRow
from ui.sorting import sorted_alphabetically
from ui.viewmodels.card_management import CardLoadError, CardManagementViewModel
from ui.windows._card_style import apply_minimum_font
from ui.windows._table_fit import fit_dialog_to_table, install_table_fit
from ui.windows.card_form_dialog import CardFormDialog

_HEADERS: list[str] = ["Apelido", "Banco", "Fechamento", "Vencimento"]


class CardsDialog(QDialog):
    """Table of cards with New / Edit / Delete / Close actions.

    Example:
        >>> CardsDialog(session_factory).new_button.text()
        'Novo cartão'
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        parent: QWidget | None = None,
    ) -> None:
        """Build the widgets, wire the signals and load the cards."""
        super().__init__(parent)
        self._viewmodel = CardManagementViewModel(session_factory)
        self._rows: list[CardRow] = []
        self.setWindowTitle("Cartões")
        self._build_widgets()
        self._build_layout()
        self._connect_signals()
        apply_minimum_font(self)
        self.reload()

    def _build_widgets(self) -> None:
        """Create the table, the action buttons and the status label."""
        self.table = QTableWidget(0, len(_HEADERS))
        self.table.setHorizontalHeaderLabels(_HEADERS)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        apply_row_stripes(self.table)  # same odd/even stripes as the Gastos table
        install_table_fit(self, self.table)
        self.new_button = QPushButton("Novo cartão")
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
        """Re-read the cards; on failure show the message and keep the table.

        Example:
            >>> dialog.reload()  # table mirrors list_cards(), status cleared
        """
        try:
            rows = self._viewmodel.list_cards()
        except CardLoadError as exc:
            self.status_label.setText(str(exc))
            return
        self.status_label.setText("")
        rows = sorted_alphabetically(rows, label=lambda row: row.nickname)
        self._fill_table(rows)
        fit_dialog_to_table(self, self.table)
        self._rows = rows
        self._update_action_buttons()

    def _fill_table(self, rows: list[CardRow]) -> None:
        """Replace the table content (this also clears the selection)."""
        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = [row.nickname, row.bank, str(row.closing_day), str(row.due_day)]
            for column, value in enumerate(values):
                self.table.setItem(index, column, QTableWidgetItem(value))

    def selected_card(self) -> CardRow | None:
        """Return the selected card row, or None without selection.

        Example:
            >>> dialog.table.selectRow(0); dialog.selected_card().nickname
            'alfa'
        """
        indexes = self.table.selectionModel().selectedRows()
        if not indexes:
            return None
        position = indexes[0].row()
        return self._rows[position] if position < len(self._rows) else None

    def _update_action_buttons(self) -> None:
        """Enable Edit/Delete only when a card is selected."""
        has_selection = self.selected_card() is not None
        self.edit_button.setEnabled(has_selection)
        self.delete_button.setEnabled(has_selection)

    def _confirm_delete(self, nickname: str) -> bool:
        """Ask for confirmation; closing the box counts as refusal.

        Example:
            >>> dialog._confirm_delete("Nubank")  # True only on "Confirmar"
        """
        box = QMessageBox(self)
        box.setWindowTitle("Excluir cartão")
        box.setText(f"Excluir o cartão '{nickname}'?")
        confirm = box.addButton("Confirmar", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.setFont(self.font())
        box.exec()
        return box.clickedButton() is confirm

    def _on_delete(self) -> None:
        """Delete the selected card after confirmation; reload or show why not."""
        card = self.selected_card()
        if card is None or not self._confirm_delete(card.nickname):
            return
        result = self._viewmodel.delete(card.id)
        if result.ok:
            self.reload()
            return
        self.status_label.setText(result.message or "")

    def _on_edit(self) -> None:
        """Open the form for the selected card."""
        card = self.selected_card()
        if card is not None:
            self._open_form(card)

    def _open_form(self, card: CardRow | None) -> None:
        """Run the card form modally and reload when it was accepted.

        Example:
            >>> dialog._open_form(None)  # "Novo cartão" form
        """
        form = CardFormDialog(self._viewmodel, card, parent=self)
        if form.exec() == QDialog.DialogCode.Accepted:
            self.reload()
