"""Form-building and draft-assembly helpers for ExpenseDialog.

Kept apart from ``expense_dialog.py`` so the dialog stays a thin controller: all
the widget construction and the field→DTO conversion live here. The functions
take the dialog as their first argument and attach the named widgets the dialog
and its tests read. No business rules live here — only widget wiring and the
boundary conversions provided by ``ui.formatting``.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Literal

from ui.dto import (
    CardRef,
    CategoryRef,
    ExpenseDraft,
    PaymentMethodRef,
    PersonRef,
)
from ui.formatting import br_to_date, reais_str_to_centavos
from core.services.expense_items import sum_items

from ui.sorting import sorted_alphabetically
from ui.viewmodels.expense_recurrence import (
    MAX_RECURRENCE_MONTHS,
    MIN_RECURRENCE_MONTHS,
)
from ui.windows._expense_dialog_items import attach_items_widgets, is_detailed
from ui.windows._expense_dialog_rateio import (
    add_rateio_rows,
    attach_rateio_widgets,
    rateio_fields_of,
    refresh_participants,
)

from PySide6.QtWidgets import (
    QComboBox,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
)

if TYPE_CHECKING:
    from ui.windows.expense_dialog import ExpenseDialog

_MODALITIES: tuple[tuple[str, str], ...] = (("Crédito", "credit"), ("Débito", "debit"))

# Upper bound of the installments spin; a Vale locks it at 1 (see ExpenseDialog).
MAX_INSTALLMENTS = 360

# Oldest year a typed purchase/due date may have; "15/12/0206" is a typo.
MIN_EXPENSE_YEAR = 2020

# 'Recorrente' selector entries (first is the default) and the months default.
_RECURRING_CHOICES: tuple[tuple[str, bool], ...] = (("Não", False), ("Sim", True))
DEFAULT_RECURRENCE_MONTHS = 12

# Combo entries for the value-type selector (first entry is the default).
_VALUE_TYPES: tuple[tuple[str, str], ...] = (
    ("Valor da parcela", "installment"),
    ("Valor total", "total"),
)

# 'Status' entries of the edit mode, keyed by "is paid". "Vencido" is not a choice:
# it is derived from the due date of an open installment.
_STATUS_CHOICES: tuple[tuple[str, bool], ...] = (("Pendente", False), ("Pago", True))


@dataclass(frozen=True)
class DialogReferences:
    """The dropdown reference lists the dialog was built from.

    ``owners`` (active members) and ``debtors`` (active debtors) feed the person
    and debtor combos (person-registration Req 7.1-7.3); ``people`` is kept for
    compatibility. They default to empty so callers that only need ``people``
    keep working.
    """

    people: list[PersonRef]
    categories: list[CategoryRef]
    payment_methods: list[PaymentMethodRef]
    cards: list[CardRef]
    owners: list[PersonRef] = field(default_factory=list)
    debtors: list[PersonRef] = field(default_factory=list)
    creditors: list[PersonRef] = field(default_factory=list)


def _fill_ref_combo(combo: QComboBox, items: list[tuple[str, int]]) -> None:
    """Populate a combo with (label, id) pairs, storing the id as item data."""
    for label, value in items:
        combo.addItem(label, value)


def _sorted_refs(items: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """(label, id) pairs in alphabetical order of the label."""
    return sorted_alphabetically(items, label=lambda pair: pair[0])


def _build_person_combo(dialog: "ExpenseDialog", refs: DialogReferences) -> QComboBox:
    """Create the owner combo (active members only) keyed by person id."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, _sorted_refs([(p.name, p.id) for p in refs.owners]))
    return combo


def _build_category_combo(dialog: "ExpenseDialog", refs: DialogReferences) -> QComboBox:
    """Create the category combo keyed by category id."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, _sorted_refs([(c.name, c.id) for c in refs.categories]))
    return combo


def _build_payment_combo(dialog: "ExpenseDialog", refs: DialogReferences) -> QComboBox:
    """Create the payment-method combo keyed by payment-method id."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, _sorted_refs([(m.name, m.id) for m in refs.payment_methods]))
    return combo


def _build_debtor_combo(dialog: "ExpenseDialog", refs: DialogReferences) -> QComboBox:
    """Create the debtor combo (active debtors only) keyed by person id."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, _sorted_refs([(p.name, p.id) for p in refs.debtors]))
    return combo


def _build_creditor_combo(dialog: "ExpenseDialog", refs: DialogReferences) -> QComboBox:
    """Create the creditor combo (active creditors only) keyed by person id."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, _sorted_refs([(p.name, p.id) for p in refs.creditors]))
    return combo


def _build_modality_combo(dialog: "ExpenseDialog") -> QComboBox:
    """Create the credit/debit modality combo keyed by its code."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, [(label, 0) for label, _ in _MODALITIES])
    for index, (_label, code) in enumerate(_MODALITIES):
        combo.setItemData(index, code)
    return combo


def _build_value_type_combo(dialog: "ExpenseDialog") -> QComboBox:
    """Create the 'installment value' / 'total value' selector keyed by its code."""
    combo = QComboBox(dialog)
    for label, code in _VALUE_TYPES:
        combo.addItem(label, code)
    return combo


def _attach_installment_mode_widgets(dialog: "ExpenseDialog") -> None:
    """Create the value-type selector and the current-installment spin.

    The spin starts at range 1..1 because M defaults to 1; the dialog widens the
    maximum whenever the installments spin changes.
    """
    dialog.value_type_label = QLabel("Tipo de valor", dialog)
    dialog.value_type_combo = _build_value_type_combo(dialog)
    dialog.current_installment_spin = QSpinBox(dialog)
    dialog.current_installment_spin.setRange(1, 1)
    dialog.current_installment_spin.setValue(1)


def _attach_recurrence_widgets(dialog: "ExpenseDialog") -> None:
    """Create the 'Recorrente' Não/Sim selector and the months spin (2..60, 12)."""
    dialog.recurring_combo = QComboBox(dialog)
    for label, flag in _RECURRING_CHOICES:
        dialog.recurring_combo.addItem(label, flag)
    dialog.recurrence_months_spin = QSpinBox(dialog)
    dialog.recurrence_months_spin.setRange(MIN_RECURRENCE_MONTHS, MAX_RECURRENCE_MONTHS)
    dialog.recurrence_months_spin.setValue(DEFAULT_RECURRENCE_MONTHS)


def _attach_widgets(dialog: "ExpenseDialog", refs: DialogReferences) -> None:
    """Create every widget and attach it to the dialog as a named attribute."""
    dialog.name_edit = QLineEdit(dialog)
    dialog.amount_edit = QLineEdit(dialog)
    attach_items_widgets(dialog)
    dialog.installments_spin = QSpinBox(dialog)
    dialog.installments_spin.setRange(1, MAX_INSTALLMENTS)
    _attach_installment_mode_widgets(dialog)
    _attach_recurrence_widgets(dialog)
    dialog.purchase_date_edit = QLineEdit(dialog)
    dialog.due_date_edit = QLineEdit(dialog)
    dialog.person_combo = _build_person_combo(dialog, refs)
    dialog.category_combo = _build_category_combo(dialog, refs)
    dialog.payment_method_combo = _build_payment_combo(dialog, refs)
    dialog.modality_combo = _build_modality_combo(dialog)
    dialog.debtor_combo = _build_debtor_combo(dialog, refs)
    dialog.creditor_combo = _build_creditor_combo(dialog, refs)
    dialog.modality_label = QLabel("Modalidade", dialog)
    dialog.debtor_label = QLabel("Devedor", dialog)
    dialog.creditor_label = QLabel("Credor", dialog)
    attach_rateio_widgets(dialog)
    dialog.status_combo = QComboBox(dialog)
    for label, paid in _STATUS_CHOICES:
        dialog.status_combo.addItem(label, paid)
    dialog.preview_label = QLabel("", dialog)
    dialog.error_label = QLabel("", dialog)
    dialog.button_box = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
        dialog,
    )


def _lay_out_form(dialog: "ExpenseDialog") -> None:
    """Arrange the labelled fields in a QFormLayout plus preview/error rows."""
    form = QFormLayout()
    dialog.form_layout = form  # rows are hidden whole via setRowVisible
    form.addRow("Nome", dialog.name_edit)
    form.addRow("Modo", dialog.mode_combo)
    form.addRow("Valor (R$)", dialog.amount_edit)
    form.addRow("Itens", dialog.items_button)
    form.addRow("Pessoa", dialog.person_combo)
    form.addRow("Categoria", dialog.category_combo)
    form.addRow("Forma de pagamento", dialog.payment_method_combo)
    form.addRow("Recorrente", dialog.recurring_combo)
    form.addRow("Meses", dialog.recurrence_months_spin)
    form.addRow("Parcelas", dialog.installments_spin)
    form.addRow("Parcela atual", dialog.current_installment_spin)
    form.addRow(dialog.value_type_label, dialog.value_type_combo)
    form.addRow(dialog.modality_label, dialog.modality_combo)
    form.addRow(dialog.debtor_label, dialog.debtor_combo)
    form.addRow(dialog.creditor_label, dialog.creditor_combo)
    form.addRow("Data de compra", dialog.purchase_date_edit)
    form.addRow("Data de vencimento", dialog.due_date_edit)
    form.addRow("Status", dialog.status_combo)
    form.setRowVisible(dialog.status_combo, False)  # shown by the edit mode only
    add_rateio_rows(form, dialog)

    layout = QVBoxLayout(dialog)
    layout.addLayout(form)
    layout.addWidget(dialog.preview_label)
    layout.addWidget(dialog.error_label)
    layout.addWidget(dialog.button_box)


def build_form(dialog: "ExpenseDialog", refs: DialogReferences) -> None:
    """Create every form widget and lay them out inside the dialog."""
    _attach_widgets(dialog, refs)
    _lay_out_form(dialog)
    refresh_participants(dialog, refs)


def _parse_optional_date(text: str) -> date | None:
    """Convert DD/MM/YYYY text to a date, or None when the field is blank.

    Expense dates start in ``MIN_EXPENSE_YEAR``: an older year is a typo.
    """
    if not text.strip():
        return None
    parsed = br_to_date(text)
    if parsed.year < MIN_EXPENSE_YEAR:
        raise ValueError(
            f"Data inválida: {text!r}. Use um ano a partir de {MIN_EXPENSE_YEAR}."
        )
    return parsed


def _modality_of(dialog: "ExpenseDialog", payment_type: str) -> Literal["credit", "debit"] | None:
    """Return the chosen modality for card payments, else None."""
    if payment_type != "card":
        return None
    return dialog.modality_combo.currentData()


def _debtor_of(dialog: "ExpenseDialog", requires_debtor: bool) -> int | None:
    """Return the selected debtor id when the category requires one, else None."""
    if not requires_debtor:
        return None
    return dialog.debtor_combo.currentData()


def _creditor_of(dialog: "ExpenseDialog", payment_type: str) -> int | None:
    """Return the selected creditor id for a debt to a person, else None."""
    if payment_type != "person_debt":
        return None
    return dialog.creditor_combo.currentData()


def _payment_method_of(
    dialog: "ExpenseDialog", refs: DialogReferences
) -> PaymentMethodRef:
    """Return the selected payment-method ref, raising when none is selected."""
    method_id = dialog.payment_method_combo.currentData()
    method = next((m for m in refs.payment_methods if m.id == method_id), None)
    if method is None:
        raise ValueError("Selecione uma forma de pagamento.")
    return method


def _requires_debtor(dialog: "ExpenseDialog", refs: DialogReferences) -> bool:
    """Tell whether the selected category requires a debtor."""
    category_id = dialog.category_combo.currentData()
    return any(c.id == category_id and c.requires_debtor for c in refs.categories)


def draft_from_dialog(
    dialog: "ExpenseDialog", refs: DialogReferences, card: CardRef | None
) -> ExpenseDraft:
    """Assemble an ExpenseDraft from the dialog's current field values.

    Converts the money and date text through ``ui.formatting`` (raising
    ``ValueError`` with a readable message the dialog surfaces) and reads each
    combo's id data. ref_month/ref_year come from the purchase or due date so a
    freshly saved expense lands in the period it belongs to; they default to
    today when neither date is set, matching the preview's non-blocking view.
    """
    method = _payment_method_of(dialog, refs)
    purchase_date = _parse_optional_date(dialog.purchase_date_edit.text())
    user_due_date = _parse_optional_date(dialog.due_date_edit.text())
    reference = purchase_date or user_due_date or date.today()
    requires_debtor = _requires_debtor(dialog, refs)
    recurrence_months = _recurrence_months_of(dialog)
    rateio = rateio_fields_of(dialog)
    # Recurring months are each 1/1, whatever the (hidden) installments spin says.
    total_installments = 1 if recurrence_months else dialog.installments_spin.value()
    detailed = is_detailed(dialog)
    # A detailed purchase has no typed amount: its total is the sum of the items.
    value_type = "total" if detailed else _value_type_of(dialog, total_installments)
    total_amount = (
        sum_items(dialog.items)
        if detailed
        else _full_total_of(dialog, value_type, total_installments)
    )
    return ExpenseDraft(
        name=dialog.name_edit.text(),
        total_amount=total_amount,
        ref_month=reference.month,
        ref_year=reference.year,
        person_id=dialog.person_combo.currentData(),
        category_id=dialog.category_combo.currentData(),
        payment_method_id=method.id,
        payment_method_type=method.type,
        total_installments=total_installments,
        purchase_date=purchase_date,
        user_due_date=user_due_date,
        modality=_modality_of(dialog, method.type),
        debtor_id=None if rateio.split else _debtor_of(dialog, requires_debtor),
        split=rateio.split,
        split_debtor_ids=rateio.debtor_ids,
        split_include_owner=rateio.include_owner,
        card=card,
        value_type=value_type,
        current_installment=1 if recurrence_months else _current_installment_of(dialog),
        recurrence_months=recurrence_months,
        detailed=detailed,
        items=list(dialog.items) if detailed else [],
        creditor_id=_creditor_of(dialog, method.type),
    )


def _recurrence_months_of(dialog: "ExpenseDialog") -> int:
    """Return the chosen month count when 'Recorrente' is Sim, else 0."""
    if not dialog.recurring_combo.currentData():
        return 0
    return dialog.recurrence_months_spin.value()


def _value_type_of(
    dialog: "ExpenseDialog", total_installments: int
) -> Literal["installment", "total"]:
    """Return 'installment' or 'total'; 'total' whenever the combo is hidden (M == 1)."""
    if total_installments <= 1:
        return "total"
    return dialog.value_type_combo.currentData()


def _full_total_of(
    dialog: "ExpenseDialog", value_type: str, total_installments: int
) -> int:
    """Convert the entered amount to the full purchase total in centavos.

    Boundary conversion (Req 1.5): in installment mode the entered value is
    per-installment, so the draft carries value x M; otherwise it is the total.
    """
    entered = reais_str_to_centavos(dialog.amount_edit.text())
    if value_type == "installment":
        return entered * total_installments
    return entered


def _current_installment_of(dialog: "ExpenseDialog") -> int:
    """Return the starting installment number chosen in the spinbox."""
    return dialog.current_installment_spin.value()
