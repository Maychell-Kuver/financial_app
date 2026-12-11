"""VoucherFormDialog — create/edit form for a Vale (voucher card).

The view only forwards the raw text to ``VoucherManagementViewModel``; every
validation rule lives there. In edit mode the user chooses how the recharge
change applies: fix the term in force, or start a new term from a month.
"""

from PySide6.QtWidgets import (
    QCheckBox,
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
from ui.sorting import sorted_alphabetically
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
        self._build_pay_flag_checks()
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
        owners = self._viewmodel.list_owners()
        # (is_tither, is_offerer) per owner id; an owner kept only because the
        # Vale already belongs to them (inactive) is absent, so no question shows.
        self._owner_roles = {o.id: (o.is_tither, o.is_offerer) for o in owners}
        entries = [(owner.name, owner.id) for owner in owners]
        voucher = self._voucher
        if voucher is not None and voucher.owner_id not in self._owner_roles:
            entries.append((voucher.owner_name, voucher.owner_id))
        for name, owner_id in sorted_alphabetically(entries, label=lambda e: e[0]):
            combo.addItem(name, owner_id)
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

    def _build_pay_flag_checks(self) -> None:
        """Create the tithe/offering questions: checked for a new Vale, else as saved."""
        voucher = self._voucher
        self.consider_tithe_check = QCheckBox("Considerar no dízimo")
        self.consider_offering_check = QCheckBox("Considerar na oferta")
        self.consider_tithe_check.setChecked(voucher is None or voucher.consider_in_tithe)
        self.consider_offering_check.setChecked(
            voucher is None or voucher.consider_in_offering
        )
        self.owner_combo.currentIndexChanged.connect(self._update_pay_flag_visibility)

    def _update_pay_flag_visibility(self) -> None:
        """Show each question only when the selected owner has the matching role.

        For a new Vale a question that appears is checked, like the initial state.
        """
        is_tither, is_offerer = self._owner_roles.get(
            self.owner_combo.currentData(), (False, False)
        )
        for check, visible in (
            (self.consider_tithe_check, is_tither),
            (self.consider_offering_check, is_offerer),
        ):
            if visible and check.isHidden() and self._voucher is None:
                check.setChecked(True)
            check.setVisible(visible)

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
        # Outside the QFormLayout so its label rows stay exactly the field labels.
        layout.addWidget(self.consider_tithe_check)
        layout.addWidget(self.consider_offering_check)
        layout.addWidget(self.error_label)
        layout.addWidget(self.button_box)
        self._update_valid_from_visibility()
        self._update_pay_flag_visibility()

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
            consider_in_tithe=self._is_answered_yes(self.consider_tithe_check),
            consider_in_offering=self._is_answered_yes(self.consider_offering_check),
        )

    @staticmethod
    def _is_answered_yes(check: QCheckBox) -> bool:
        """A hidden question counts as "no", whatever its leftover state."""
        return check.isChecked() and not check.isHidden()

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
