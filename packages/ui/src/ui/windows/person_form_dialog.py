"""PersonFormDialog — create/edit form for a person (person-registration Req 5).

The view forwards raw text to ``PersonManagementViewModel`` (all validation
lives there) and only recalculates tithe, offering and net salary live for
display, using ``calculate_pay`` and ``exact_centavos_to_reais_str``.
"""

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from core.services.person_pay import calculate_pay
from ui.dto import PersonFormValues, PersonOperationResult
from ui.formatting import exact_centavos_to_reais_str, reais_str_to_centavos
from ui.viewmodels.person_management import (
    PersonLoadError,
    PersonManagementViewModel,
)
from ui.windows._card_style import apply_minimum_font

PERCENT_ERROR_MESSAGE: str = (
    "Percentual de oferta inválido: informe um número inteiro de 0 a 100."
)


def _parse_percent(text: str) -> int | None:
    """Return the integer percent in 0..100, or None when ``text`` is invalid."""
    stripped = text.strip()
    if not (stripped.isascii() and stripped.isdigit()):
        return None
    value = int(stripped)
    return value if 0 <= value <= 100 else None


class PersonFormDialog(QDialog):
    """Form to create (``person_id=None``) or edit a person.

    Example:
        >>> PersonFormDialog(viewmodel, None, None).windowTitle()
        'Nova pessoa'
    """

    def __init__(
        self,
        viewmodel: PersonManagementViewModel,
        person_id: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build widgets, prefill in edit mode, then wire live recalculation."""
        super().__init__(parent)
        self._viewmodel = viewmodel
        self._person_id = person_id
        self._last_gross = 0
        self._last_deductions = 0
        self._last_percent = 0
        self.setWindowTitle("Nova pessoa" if person_id is None else "Editar pessoa")
        self._build_widgets()
        self._build_layout()
        self._prefill()
        self._connect_recalculation()
        self._recalculate()
        apply_minimum_font(self)

    def _build_widgets(self) -> None:
        """Create inputs, calculated-value labels, error label and buttons."""
        self.name_edit = QLineEdit()
        # Independent roles: a spouse can be both (owns expenses and owes others).
        self.owner_check = QCheckBox("Membro (pode ser dono)")
        self.owner_check.setChecked(True)
        self.debtor_check = QCheckBox("Devedor (pode ser devedor)")
        self.gross_salary_edit = QLineEdit("0,00")
        self.deductions_edit = QLineEdit("0,00")
        self.tither_check = QCheckBox("Dizimista")
        self.tithe_label = QLabel("")
        self.offerer_check = QCheckBox("Ofertante")
        self.offering_percent_edit = QLineEdit("0")
        self.offering_label = QLabel("")
        self.net_salary_label = QLabel("")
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
        """Place the labeled fields, the error label and the buttons."""
        form = QFormLayout()
        form.addRow("Nome", self.name_edit)
        form.addRow("Papéis", self.owner_check)
        form.addRow("", self.debtor_check)
        form.addRow("Salário bruto", self.gross_salary_edit)
        form.addRow("Descontos", self.deductions_edit)
        form.addRow(self.tither_check, self.tithe_label)
        form.addRow(self.offerer_check, self.offering_percent_edit)
        form.addRow("", self.offering_label)
        form.addRow("Salário líquido", self.net_salary_label)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addWidget(self.button_box)

    def _prefill(self) -> None:
        """In edit mode, show the stored values; on load failure show the error."""
        if self._person_id is None:
            return
        try:
            values = self._viewmodel.get_form_values(self._person_id)
        except PersonLoadError as exc:
            self.error_label.setText(str(exc))
            return
        self.name_edit.setText(values.name)
        self.owner_check.setChecked(values.can_own)
        self.debtor_check.setChecked(values.can_be_debtor)
        self.gross_salary_edit.setText(values.gross_salary_text)
        self.deductions_edit.setText(values.salary_deductions_text)
        self.tither_check.setChecked(values.is_tither)
        self.offerer_check.setChecked(values.is_offerer)
        self.offering_percent_edit.setText(values.offering_percent_text)

    def _connect_recalculation(self) -> None:
        """Recalculate directly on every relevant change (well under 200 ms)."""
        for edit in (
            self.gross_salary_edit,
            self.deductions_edit,
            self.offering_percent_edit,
        ):
            edit.textChanged.connect(self._recalculate)
        self.tither_check.toggled.connect(self._recalculate)
        self.offerer_check.toggled.connect(self._recalculate)

    @staticmethod
    def _parse_money(text: str, last_valid: int) -> int:
        """Centavos from ``text``, or ``last_valid`` while the text is invalid."""
        try:
            return reais_str_to_centavos(text)
        except ValueError:
            return last_valid

    def _refresh_inputs(self) -> None:
        """Update the last valid money/percent values and the percent error."""
        self._last_gross = self._parse_money(
            self.gross_salary_edit.text(), self._last_gross
        )
        self._last_deductions = self._parse_money(
            self.deductions_edit.text(), self._last_deductions
        )
        percent = _parse_percent(self.offering_percent_edit.text())
        if percent is not None:
            self._last_percent = percent
        offerer_error = self.offerer_check.isChecked() and percent is None
        self.error_label.setText(PERCENT_ERROR_MESSAGE if offerer_error else "")

    def _recalculate(self) -> None:
        """Refresh tithe, offering and net salary from the last valid inputs."""
        self._refresh_inputs()
        is_tither = self.tither_check.isChecked()
        is_offerer = self.offerer_check.isChecked()
        pay = calculate_pay(
            self._last_gross,
            self._last_deductions,
            is_tither,
            is_offerer,
            self._last_percent,
        )
        tithe = exact_centavos_to_reais_str(pay.tithe)
        offering = exact_centavos_to_reais_str(pay.offering)
        self.tithe_label.setText(f"Dízimo: {tithe}")
        self.offering_label.setText(f"Oferta: {offering}")
        self.net_salary_label.setText(exact_centavos_to_reais_str(pay.net_salary))
        self.tithe_label.setVisible(is_tither)
        self.offering_percent_edit.setVisible(is_offerer)
        self.offering_label.setVisible(is_offerer)

    def _raw_values(self) -> PersonFormValues:
        """Collect the text exactly as typed; percent is 0 unless Ofertante."""
        is_offerer = self.offerer_check.isChecked()
        return PersonFormValues(
            name=self.name_edit.text(),
            can_own=self.owner_check.isChecked(),
            can_be_debtor=self.debtor_check.isChecked(),
            gross_salary_text=self.gross_salary_edit.text(),
            salary_deductions_text=self.deductions_edit.text(),
            is_tither=self.tither_check.isChecked(),
            is_offerer=is_offerer,
            offering_percent_text=self.offering_percent_edit.text() if is_offerer else "0",
        )

    def _submit(self, values: PersonFormValues) -> PersonOperationResult:
        """Ask the viewmodel to create or update, depending on the mode."""
        if self._person_id is None:
            return self._viewmodel.create(values)
        return self._viewmodel.update(self._person_id, values)

    @staticmethod
    def _error_text(result: PersonOperationResult) -> str:
        """Join field errors and the general message into one pt-BR text."""
        lines = [error.message for error in result.errors]
        if result.message:
            lines.append(result.message)
        return "\n".join(lines)

    def on_accept(self) -> None:
        """Delegate to the viewmodel; accept on ok, else show errors and stay open.

        Example:
            >>> dialog.on_accept()  # invalid -> error_label filled, fields kept
        """
        result = self._submit(self._raw_values())
        if result.ok:
            self.accept()
            return
        self.error_label.setText(self._error_text(result))
