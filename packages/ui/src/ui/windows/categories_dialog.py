"""CategoriesDialog — list and manage categories.

The view holds no business rules: listing, deactivating and reactivating go
through ``CategoryManagementViewModel``. There is deliberately no delete action,
and the built-in "Devem" has Editar/Desativar disabled.
"""

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.orm import Session, sessionmaker

from ui.appearance import apply_row_stripes
from ui.dto import CategoryOperationResult, CategoryRow
from ui.sorting import sorted_alphabetically
from ui.viewmodels.category_management import (
    CategoryLoadError,
    CategoryManagementViewModel,
)
from ui.windows._card_style import apply_minimum_font
from ui.windows._table_fit import fit_dialog_to_table, install_table_fit
from ui.windows.category_form_dialog import CategoryFormDialog

_HEADERS: list[str] = ["Nome", "Situação"]


class CategoriesDialog(QDialog):
    """Table of categories with Cadastrar / Editar / Desativar / Reativar / Fechar.

    Example:
        >>> CategoriesDialog(session_factory).new_button.text()
        'Cadastrar'
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        parent: QWidget | None = None,
    ) -> None:
        """Build the widgets, wire the signals and load the categories."""
        super().__init__(parent)
        self._viewmodel = CategoryManagementViewModel(session_factory)
        self._rows: list[CategoryRow] = []
        self.setWindowTitle("Categorias")
        self._build_widgets()
        self._build_layout()
        self._connect_signals()
        apply_minimum_font(self)
        self.reload()

    def _build_widgets(self) -> None:
        self.table = QTableWidget(0, len(_HEADERS))
        self.table.setHorizontalHeaderLabels(_HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        apply_row_stripes(self.table)  # same odd/even stripes as the Gastos table
        install_table_fit(self, self.table)
        self.new_button = QPushButton("Cadastrar")
        self.edit_button = QPushButton("Editar")
        self.deactivate_button = QPushButton("Desativar")
        self.reactivate_button = QPushButton("Reativar")
        self.close_button = QPushButton("Fechar")
        self.status_label = QLabel("")

    def _build_layout(self) -> None:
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
        layout.addWidget(self.status_label)
        layout.addLayout(buttons)

    def _connect_signals(self) -> None:
        self.new_button.clicked.connect(lambda: self._open_form(None))
        self.edit_button.clicked.connect(self._on_edit)
        self.deactivate_button.clicked.connect(self._on_deactivate)
        self.reactivate_button.clicked.connect(self._on_reactivate)
        self.close_button.clicked.connect(self.reject)
        self.table.itemSelectionChanged.connect(self._update_action_buttons)

    def reload(self) -> None:
        """Re-read the categories; on failure show the message, keep the table."""
        try:
            rows = self._viewmodel.list_rows()
        except CategoryLoadError as exc:
            self.status_label.setText(str(exc))
            return
        self.status_label.setText("")
        rows = sorted_alphabetically(rows, label=lambda row: row.name)
        self._fill_table(rows)
        fit_dialog_to_table(self, self.table)
        self._rows = rows
        self._update_action_buttons()

    def _fill_table(self, rows: list[CategoryRow]) -> None:
        """Replace the table content (this also clears the selection)."""
        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            for column, value in enumerate([row.name, row.status_label]):
                self.table.setItem(index, column, QTableWidgetItem(value))

    def selected_category(self) -> CategoryRow | None:
        """Return the selected row, or None without selection.

        Example:
            >>> dialog.table.selectRow(0); dialog.selected_category().name
            'Devem'
        """
        indexes = self.table.selectionModel().selectedRows()
        if not indexes:
            return None
        position = indexes[0].row()
        return self._rows[position] if position < len(self._rows) else None

    def _update_action_buttons(self) -> None:
        """Row actions need a selection that is not the built-in category."""
        category = self.selected_category()
        editable = category is not None and not category.builtin
        self.edit_button.setEnabled(editable)
        self.deactivate_button.setEnabled(editable and category.active)
        self.reactivate_button.setEnabled(editable and not category.active)

    def _finish(self, result: CategoryOperationResult) -> None:
        """Reload on success; otherwise show why and keep the previous state."""
        if result.ok:
            self.reload()
            return
        self.status_label.setText(result.message or "")

    def _on_deactivate(self) -> None:
        category = self.selected_category()
        if category is not None:
            self._finish(self._viewmodel.deactivate(category.id))

    def _on_reactivate(self) -> None:
        category = self.selected_category()
        if category is not None:
            self._finish(self._viewmodel.reactivate(category.id))

    def _on_edit(self) -> None:
        category = self.selected_category()
        if category is not None:
            self._open_form(category.id)

    def _open_form(self, category_id: int | None) -> None:
        """Run the category form modally and reload when it was accepted."""
        form = CategoryFormDialog(self._viewmodel, category_id, parent=self)
        if form.exec() == QDialog.DialogCode.Accepted:
            self.reload()
