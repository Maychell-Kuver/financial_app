"""PeopleDialog — list and manage people (person-registration Req 6.3-6.11).

The view holds no business rules: listing, deactivating and reactivating go
through ``PersonManagementViewModel``. There is deliberately no delete action.
"""

from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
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

from ui.dto import PersonOperationResult, PersonRow
from ui.viewmodels.person_management import (
    PersonLoadError,
    PersonManagementViewModel,
)
from ui.windows._card_style import apply_minimum_font
from ui.windows.person_form_dialog import PersonFormDialog

_HEADERS: list[str] = [
    "Nome",
    "Tipo",
    "Situação",
    "Salário líquido",
    "Total Dízimo",
    "Total Oferta",
]
EMPTY_MESSAGE: str = "Nenhuma pessoa cadastrada."


class PeopleDialog(QDialog):
    """Table of people with Cadastrar / Editar / Desativar / Reativar / Fechar.

    Example:
        >>> PeopleDialog(session_factory).new_button.text()
        'Cadastrar'
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        parent: QWidget | None = None,
    ) -> None:
        """Build the widgets, wire the signals and load the people."""
        super().__init__(parent)
        self._viewmodel = PersonManagementViewModel(session_factory)
        self._rows: list[PersonRow] = []
        self.setWindowTitle("Pessoas")
        self._build_widgets()
        self._build_layout()
        self._connect_signals()
        apply_minimum_font(self)
        self.reload()

    def _build_widgets(self) -> None:
        """Create the table, the action buttons and the labels."""
        self.table = QTableWidget(0, len(_HEADERS))
        self.table.setHorizontalHeaderLabels(_HEADERS)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSizeAdjustPolicy(
            QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents
        )
        self.new_button = QPushButton("Cadastrar")
        self.edit_button = QPushButton("Editar")
        self.deactivate_button = QPushButton("Desativar")
        self.reactivate_button = QPushButton("Reativar")
        self.close_button = QPushButton("Fechar")
        self.status_label = QLabel("")
        self.empty_label = QLabel(EMPTY_MESSAGE)

    def _build_layout(self) -> None:
        """Place the table, the labels and the button row."""
        buttons = QHBoxLayout()
        for button in (
            self.new_button,
            self.edit_button,
            self.deactivate_button,
            self.reactivate_button,
            self.close_button,
        ):
            buttons.addWidget(button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addWidget(self.empty_label)
        layout.addWidget(self.status_label)
        layout.addLayout(buttons)

    def _connect_signals(self) -> None:
        """Wire buttons and selection changes to their handlers."""
        self.new_button.clicked.connect(lambda: self._open_form(None))
        self.edit_button.clicked.connect(self._on_edit)
        self.deactivate_button.clicked.connect(self._on_deactivate)
        self.reactivate_button.clicked.connect(self._on_reactivate)
        self.close_button.clicked.connect(self.reject)
        self.table.itemSelectionChanged.connect(self._update_action_buttons)

    def reload(self) -> None:
        """Re-read the people; on failure show the message and keep the table.

        Example:
            >>> dialog.reload()  # table mirrors list_rows(), status cleared
        """
        try:
            rows = self._viewmodel.list_rows()
        except PersonLoadError as exc:
            self.status_label.setText(str(exc))
            return
        self.status_label.setText("")
        self._fill_table(rows)
        self._fit_size_to_table()
        self._rows = rows
        self.empty_label.setVisible(not rows)
        self._update_action_buttons()

    def _fill_table(self, rows: list[PersonRow]) -> None:
        """Replace the table content (this also clears the selection)."""
        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = [
                row.name,
                row.type_label,
                row.status_label,
                row.net_salary_text,
                row.tithe_total_text,
                row.offering_total_text,
            ]
            for column, value in enumerate(values):
                self.table.setItem(index, column, QTableWidgetItem(value))

    def _fit_size_to_table(self) -> None:
        """Size columns to their content and grow the dialog to show all of it.

        The table's size hint follows its content (AdjustToContents), so the
        dialog's hint covers every column and row (Qt caps it at the screen).
        The current size only counts once the dialog is on screen: before
        that, a dialog with a parent starts at Qt's placeholder 100x30, which
        made it open with no visible rows. Never shrinks a size the user chose.
        """
        self.table.resizeColumnsToContents()
        width = max(self.sizeHint().width(), self._width_for_columns())
        height = self.sizeHint().height()
        if self.isVisible():
            width, height = max(width, self.width()), max(height, self.height())
        self.resize(width, height)

    def _width_for_columns(self) -> int:
        """Dialog width that shows every column (the cached table hint lags behind)."""
        margins = self.layout().contentsMargins()
        return (
            self.table.horizontalHeader().length()
            + self.table.verticalHeader().sizeHint().width()
            + 2 * self.table.frameWidth()
            + margins.left()
            + margins.right()
        )

    def selected_person(self) -> PersonRow | None:
        """Return the selected person row, or None without selection.

        Example:
            >>> dialog.table.selectRow(0); dialog.selected_person().name
            'Ana'
        """
        indexes = self.table.selectionModel().selectedRows()
        if not indexes:
            return None
        position = indexes[0].row()
        return self._rows[position] if position < len(self._rows) else None

    def _update_action_buttons(self) -> None:
        """Edit needs a selection; Desativar/Reativar depend on its status."""
        person = self.selected_person()
        self.edit_button.setEnabled(person is not None)
        self.deactivate_button.setEnabled(person is not None and person.active)
        self.reactivate_button.setEnabled(person is not None and not person.active)

    def _confirm_deactivate(self, name: str) -> bool:
        """Ask for confirmation; closing the box counts as refusal.

        Example:
            >>> dialog._confirm_deactivate("Ana")  # True only on "Confirmar"
        """
        box = QMessageBox(self)
        box.setWindowTitle("Desativar pessoa")
        box.setText(f"Desativar a pessoa '{name}'?")
        confirm = box.addButton("Confirmar", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.setFont(self.font())
        box.exec()
        return box.clickedButton() is confirm

    def _finish(self, result: PersonOperationResult) -> None:
        """Reload on success; otherwise show why and keep the previous state."""
        if result.ok:
            self.reload()
            return
        self.status_label.setText(result.message or "")

    def _on_deactivate(self) -> None:
        """Deactivate the selected person after confirmation."""
        person = self.selected_person()
        if person is None or not self._confirm_deactivate(person.name):
            return
        self._finish(self._viewmodel.deactivate(person.id))

    def _on_reactivate(self) -> None:
        """Reactivate the selected person (no confirmation, Req 6.9)."""
        person = self.selected_person()
        if person is not None:
            self._finish(self._viewmodel.reactivate(person.id))

    def _on_edit(self) -> None:
        """Open the form for the selected person."""
        person = self.selected_person()
        if person is not None:
            self._open_form(person.id)

    def _open_form(self, person_id: int | None) -> None:
        """Run the person form modally and reload when it was accepted."""
        form = PersonFormDialog(self._viewmodel, person_id, parent=self)
        if form.exec() == QDialog.DialogCode.Accepted:
            self.reload()
