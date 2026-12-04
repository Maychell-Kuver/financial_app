"""VoucherFormDialog — create/edit form for a Vale (voucher card).

The view only forwards the raw text to ``VoucherManagementViewModel``; every
validation rule lives there. In edit mode the user chooses how the recharge
change applies: fix the term in force, or start a new term from a month.
"""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ui.dto import RechargeEditMode, VoucherFormValues, VoucherOperationResult, VoucherRow
from ui.formatting import centavos_to_reais_str
from ui.viewmodels.voucher_management import VoucherManagementViewModel
from ui.windows._card_style import apply_minimum_font

_MODES: tuple[tuple[str, RechargeEditMode], ...] = (
    ("Corrigir vigência atual", "correct_current"),
    ("Nova a partir do mês", "new_from_month"),
)
_NEW_FROM_MONTH_INDEX = 1


class VoucherFormDialog(QDialog):
    """Form to create (``voucher=None``) or edit a Vale.

    Example:
        >>> VoucherFormDialog(viewmodel, None).windowTitle()
        'Novo vale'
    """

    def __init__(
        self,
        viewmodel: VoucherManagementViewModel,
        voucher: VoucherRow | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the widgets, prefill them in edit mode and wire the buttons."""
        super().__init__(parent)
        self._viewmodel = viewmodel
        self._voucher = voucher
        self.setWindowTitle("Novo vale" if voucher is None else "Editar vale")
        self._build_widgets()
        self._prefill(voucher)
        self._build_layout()
        apply_minimum_font(self)

    def _build_widgets(self) -> None:
        """Create the inputs, the optional mode selector and the buttons."""
        self.nickname_edit = QLineEdit()
        self.owner_combo = self._build_owner_combo()
        self.amount_edit = QLineEdit()
        self.recharge_day_edit = QLineEdit()
        self.valid_from_label = QLabel("Válido desde (MM/AAAA)")
        self.valid_from_edit = QLineEdit(self._viewmodel.default_valid_from())
        self.mode_combo = self._build_mode_combo()
        self.error_label = QLabel("")
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.button_box.button(QDialogButtonBox.StandardButton.Ok).setText("OK")
        self.button_box.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        self.button_box.accepted.connect(self.on_accept)
        self.button_box.rejected.connect(self.reject)

    def _build_owner_combo(self) -> QComboBox:
        """List the active members; keep an inactive current owner selectable."""
        combo = QComboBox()
        for owner in self._viewmodel.list_owners():
            combo.addItem(owner.name, owner.id)
        voucher = self._voucher
        if voucher is not None and combo.findData(voucher.owner_id) < 0:
            combo.addItem(voucher.owner_name, voucher.owner_id)
        return combo

    def _build_mode_combo(self) -> QComboBox | None:
        """Edit mode only: how the recharge change applies (None when creating)."""
        if self._voucher is None:
            return None
        combo = QComboBox()
        for label, code in _MODES:
            combo.addItem(label, code)
        combo.currentIndexChanged.connect(self._update_valid_from_visibility)
        return combo

    def _prefill(self, voucher: VoucherRow | None) -> None:
        """Show the Vale's current values when editing."""
        if voucher is None:
            return
        self.nickname_edit.setText(voucher.nickname)
        self.owner_combo.setCurrentIndex(self.owner_combo.findData(voucher.owner_id))
        if voucher.amount_centavos is not None:
            amount = centavos_to_reais_str(voucher.amount_centavos).removeprefix("R$ ")
            self.amount_edit.setText(amount)
        if voucher.recharge_day is not None:
            self.recharge_day_edit.setText(str(voucher.recharge_day))

    def _build_layout(self) -> None:
        """Place the labeled fields, the error label and the buttons."""
        form = QFormLayout()
        form.addRow("Apelido", self.nickname_edit)
        form.addRow("Dono", self.owner_combo)
        form.addRow("Valor da recarga (R$)", self.amount_edit)
        form.addRow("Dia da recarga", self.recharge_day_edit)
        if self.mode_combo is not None:
            form.addRow("Alteração da recarga", self.mode_combo)
        form.addRow(self.valid_from_label, self.valid_from_edit)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addWidget(self.button_box)
        self._update_valid_from_visibility()

    def _update_valid_from_visibility(self) -> None:
        """Edit mode asks for the start month only when a new term is created."""
        combo = self.mode_combo
        visible = combo is None or combo.currentIndex() == _NEW_FROM_MONTH_INDEX
        self.valid_from_label.setVisible(visible)
        self.valid_from_edit.setVisible(visible)

    def _raw_values(self) -> VoucherFormValues:
        """Collect the text exactly as typed, with no trimming or parsing."""
        return VoucherFormValues(
            nickname=self.nickname_edit.text(),
            owner_id=self.owner_combo.currentData(),
            amount=self.amount_edit.text(),
            recharge_day=self.recharge_day_edit.text(),
            valid_from=self.valid_from_edit.text(),
        )

    def _submit(self, values: VoucherFormValues) -> VoucherOperationResult:
        """Ask the viewmodel to create or update, depending on the mode."""
        if self._voucher is None or self.mode_combo is None:
            return self._viewmodel.create(values)
        mode: RechargeEditMode = self.mode_combo.currentData()
        return self._viewmodel.update(self._voucher.id, values, mode)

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
