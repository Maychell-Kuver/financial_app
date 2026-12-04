"""CategoryFormDialog — create/edit form for a category (name only).

The view forwards the raw text to ``CategoryManagementViewModel``; all
validation lives there.
"""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ui.dto import CategoryOperationResult
from ui.viewmodels.category_management import (
    CategoryLoadError,
    CategoryManagementViewModel,
)
from ui.windows._card_style import apply_minimum_font


class CategoryFormDialog(QDialog):
    """Form to create (``category_id=None``) or rename a category.

    Example:
        >>> CategoryFormDialog(viewmodel, None).windowTitle()
        'Nova categoria'
    """

    def __init__(
        self,
        viewmodel: CategoryManagementViewModel,
        category_id: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build widgets and, in edit mode, prefill the stored name."""
        super().__init__(parent)
        self._viewmodel = viewmodel
        self._category_id = category_id
        creating = category_id is None
        self.setWindowTitle("Nova categoria" if creating else "Editar categoria")
        self._build_widgets()
        self._build_layout()
        self._prefill()
        apply_minimum_font(self)

    def _build_widgets(self) -> None:
        self.name_edit = QLineEdit()
        self.error_label = QLabel("")
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.button_box.button(QDialogButtonBox.StandardButton.Ok).setText("OK")
        self.button_box.button(QDialogButtonBox.StandardButton.Cancel).setText(
            "Cancelar"
        )
        self.button_box.accepted.connect(self.on_accept)
        self.button_box.rejected.connect(self.reject)

    def _build_layout(self) -> None:
        form = QFormLayout()
        form.addRow("Nome", self.name_edit)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addWidget(self.button_box)

    def _prefill(self) -> None:
        """In edit mode show the stored name; on load failure show the error."""
        if self._category_id is None:
            return
        try:
            self.name_edit.setText(self._viewmodel.get_name(self._category_id))
        except CategoryLoadError as exc:
            self.error_label.setText(str(exc))

    def _submit(self) -> CategoryOperationResult:
        name = self.name_edit.text()
        if self._category_id is None:
            return self._viewmodel.create(name)
        return self._viewmodel.rename(self._category_id, name)

    def on_accept(self) -> None:
        """Delegate to the viewmodel; accept on ok, else show why and stay open."""
        result = self._submit()
        if result.ok:
            self.accept()
            return
        self.error_label.setText(result.message or "")
