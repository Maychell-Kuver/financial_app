"""Form-building and draft-assembly helpers for ExpenseDialog.

Kept apart from ``expense_dialog.py`` so the dialog stays a thin controller: all
the widget construction and the field→DTO conversion live here. The functions
take the dialog as their first argument and attach the named widgets the dialog
and its tests read. No business rules live here — only widget wiring and the
boundary conversions provided by ``ui.formatting``.
"""

from dataclasses import dataclass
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


@dataclass(frozen=True)
class DialogReferences:
    """The dropdown reference lists the dialog was built from."""

    people: list[PersonRef]
    categories: list[CategoryRef]
    payment_methods: list[PaymentMethodRef]
    cards: list[CardRef]


def _fill_ref_combo(combo: QComboBox, items: list[tuple[str, int]]) -> None:
    """Populate a combo with (label, id) pairs, storing the id as item data."""
    for label, value in items:
        combo.addItem(label, value)


def _build_person_combo(dialog: "ExpenseDialog", refs: DialogReferences) -> QComboBox:
    """Create the person combo keyed by person id."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, [(p.name, p.id) for p in refs.people])
    return combo


def _build_category_combo(dialog: "ExpenseDialog", refs: DialogReferences) -> QComboBox:
    """Create the category combo keyed by category id."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, [(c.name, c.id) for c in refs.categories])
    return combo


def _build_payment_combo(dialog: "ExpenseDialog", refs: DialogReferences) -> QComboBox:
    """Create the payment-method combo keyed by payment-method id."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, [(m.name, m.id) for m in refs.payment_methods])
    return combo


def _build_debtor_combo(dialog: "ExpenseDialog", refs: DialogReferences) -> QComboBox:
    """Create the debtor combo keyed by person id (shares the people list)."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, [(p.name, p.id) for p in refs.people])
    return combo


def _build_modality_combo(dialog: "ExpenseDialog") -> QComboBox:
    """Create the credit/debit modality combo keyed by its code."""
    combo = QComboBox(dialog)
    _fill_ref_combo(combo, [(label, 0) for label, _ in _MODALITIES])
    for index, (_label, code) in enumerate(_MODALITIES):
        combo.setItemData(index, code)
    return combo


def _attach_widgets(dialog: "ExpenseDialog", refs: DialogReferences) -> None:
    """Create every widget and attach it to the dialog as a named attribute."""
    dialog.name_edit = QLineEdit(dialog)
    dialog.amount_edit = QLineEdit(dialog)
    dialog.installments_spin = QSpinBox(dialog)
    dialog.installments_spin.setRange(1, 360)
    dialog.purchase_date_edit = QLineEdit(dialog)
    dialog.due_date_edit = QLineEdit(dialog)
    dialog.person_combo = _build_person_combo(dialog, refs)
    dialog.category_combo = _build_category_combo(dialog, refs)
    dialog.payment_method_combo = _build_payment_combo(dialog, refs)
    dialog.modality_combo = _build_modality_combo(dialog)
    dialog.debtor_combo = _build_debtor_combo(dialog, refs)
    dialog.modality_label = QLabel("Modalidade", dialog)
    dialog.debtor_label = QLabel("Devedor", dialog)
    dialog.preview_label = QLabel("", dialog)
    dialog.error_label = QLabel("", dialog)
    dialog.button_box = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
        dialog,
    )


def _lay_out_form(dialog: "ExpenseDialog") -> None:
    """Arrange the labelled fields in a QFormLayout plus preview/error rows."""
    form = QFormLayout()
    form.addRow("Nome", dialog.name_edit)
    form.addRow("Valor (R$)", dialog.amount_edit)
    form.addRow("Parcelas", dialog.installments_spin)
    form.addRow("Pessoa", dialog.person_combo)
    form.addRow("Categoria", dialog.category_combo)
    form.addRow("Forma de pagamento", dialog.payment_method_combo)
    form.addRow(dialog.modality_label, dialog.modality_combo)
    form.addRow(dialog.debtor_label, dialog.debtor_combo)
    form.addRow("Data de compra", dialog.purchase_date_edit)
    form.addRow("Data de vencimento", dialog.due_date_edit)

    layout = QVBoxLayout(dialog)
    layout.addLayout(form)
    layout.addWidget(dialog.preview_label)
    layout.addWidget(dialog.error_label)
    layout.addWidget(dialog.button_box)


def build_form(dialog: "ExpenseDialog", refs: DialogReferences) -> None:
    """Create every form widget and lay them out inside the dialog."""
    _attach_widgets(dialog, refs)
    _lay_out_form(dialog)


def _parse_optional_date(text: str) -> date | None:
    """Convert DD/MM/YYYY text to a date, or None when the field is blank."""
    if not text.strip():
        return None
    return br_to_date(text)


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
    return ExpenseDraft(
        name=dialog.name_edit.text(),
        total_amount=reais_str_to_centavos(dialog.amount_edit.text()),
        ref_month=reference.month,
        ref_year=reference.year,
        person_id=dialog.person_combo.currentData(),
        category_id=dialog.category_combo.currentData(),
        payment_method_id=method.id,
        payment_method_type=method.type,
        total_installments=dialog.installments_spin.value(),
        purchase_date=purchase_date,
        user_due_date=user_due_date,
        modality=_modality_of(dialog, method.type),
        debtor_id=_debtor_of(dialog, requires_debtor),
        split=False,
        split_debtor_ids=[],
        card=card,
    )
