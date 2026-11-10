"""CardFormDialog — create/edit form for a card (card-management Req 9).

The view only forwards the raw text to ``CardManagementViewModel``; every
validation rule lives there (Req 9.4).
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

from ui.dto import CardFormValues, CardOperationResult, CardRow
from ui.viewmodels.card_management import CardManagementViewModel
from ui.windows._card_style import apply_minimum_font


class CardFormDialog(QDialog):
    """Form to create (``card=None``) or edit a card.

    Example:
        >>> CardFormDialog(viewmodel, None).windowTitle()
        'Novo cartão'
    """

    def __init__(
        self,
        viewmodel: CardManagementViewModel,
        card: CardRow | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the widgets, prefill them in edit mode and wire the buttons."""
        super().__init__(parent)
        self._viewmodel = viewmodel
        self._card = card
        self.setWindowTitle("Novo cartão" if card is None else "Editar cartão")
        self._build_widgets()
        self._prefill(card)
        self._build_layout()
        apply_minimum_font(self)

    def _build_widgets(self) -> None:
        """Create the inputs, the error label and the OK/Cancel buttons."""
        self.nickname_edit = QLineEdit()
        self.bank_edit = QLineEdit()
        self.closing_day_edit = QLineEdit()
        self.due_day_edit = QLineEdit()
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

    def _prefill(self, card: CardRow | None) -> None:
        """Show the card's current values when editing."""
        if card is None:
            return
        self.nickname_edit.setText(card.nickname)
        self.bank_edit.setText(card.bank)
        self.closing_day_edit.setText(str(card.closing_day))
        self.due_day_edit.setText(str(card.due_day))

    def _build_layout(self) -> None:
        """Place the labeled fields, the error label and the buttons."""
        form = QFormLayout()
        form.addRow("Apelido", self.nickname_edit)
        form.addRow("Banco", self.bank_edit)
        form.addRow("Dia de fechamento", self.closing_day_edit)
        form.addRow("Dia de vencimento", self.due_day_edit)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addWidget(self.button_box)

    def _raw_values(self) -> CardFormValues:
        """Collect the text exactly as typed, with no trimming or parsing."""
        return CardFormValues(
            nickname=self.nickname_edit.text(),
            bank=self.bank_edit.text(),
            closing_day=self.closing_day_edit.text(),
            due_day=self.due_day_edit.text(),
        )

    def _submit(self, values: CardFormValues) -> CardOperationResult:
        """Ask the viewmodel to create or update, depending on the mode."""
        if self._card is None:
            return self._viewmodel.create(values)
        return self._viewmodel.update(self._card.id, values)

    def on_accept(self) -> None:
        """Delegate to the viewmodel; accept on ok, else show errors and stay open.

        Example:
            >>> dialog.on_accept()  # invalid -> error_label filled, fields kept
        """
        result = self._submit(self._raw_values())
        if result.ok:
            self.accept()
            return
        self.error_label.setText("\n".join(result.messages))
