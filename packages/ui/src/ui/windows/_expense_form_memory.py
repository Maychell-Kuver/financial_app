"""Session memory of the expense form: the next dialog opens prefilled.

Someone launching many expenses on the same card would otherwise reselect the
person, category, payment method and so on every time. ``MainWindow`` owns one
``ExpenseFormMemory`` and hands it to every new-expense dialog; the dialog
stores a ``RememberedForm`` after each successful save and restores it on open.
Name and amount are never remembered: they differ on every expense.

The memory lives only in the running session by design (not in the database).
Functions take the dialog as first argument, like ``_expense_dialog_build``.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ui.windows._expense_dialog_rateio import _ID_ROLE, _checked_ids, refresh_participants

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox

if TYPE_CHECKING:
    from ui.windows.expense_dialog import ExpenseDialog


@dataclass(frozen=True)
class RememberedForm:
    """The widget values worth keeping between two expenses (no name/amount)."""

    person_id: int | None
    category_id: int | None
    payment_method_id: int | None
    modality: str | None
    debtor_id: int | None
    installments: int
    current_installment: int
    value_type: str | None
    recurring: bool
    recurrence_months: int
    purchase_date_text: str
    due_date_text: str
    split: bool
    split_person_ids: tuple[int, ...]


class ExpenseFormMemory:
    """Holds the form of the last saved expense; injected, never global."""

    def __init__(self) -> None:
        self._form: RememberedForm | None = None

    def remember(self, form: RememberedForm) -> None:
        """Replace the remembered form with ``form``."""
        self._form = form

    def recall(self) -> RememberedForm | None:
        """Return the remembered form, or None before any successful save."""
        return self._form


def capture_form(dialog: "ExpenseDialog") -> RememberedForm:
    """Read the dialog's widgets into a ``RememberedForm`` (no name/amount)."""
    return RememberedForm(
        person_id=dialog.person_combo.currentData(),
        category_id=dialog.category_combo.currentData(),
        payment_method_id=dialog.payment_method_combo.currentData(),
        modality=dialog.modality_combo.currentData(),
        debtor_id=dialog.debtor_combo.currentData(),
        installments=dialog.installments_spin.value(),
        current_installment=dialog.current_installment_spin.value(),
        value_type=dialog.value_type_combo.currentData(),
        recurring=bool(dialog.recurring_combo.currentData()),
        recurrence_months=dialog.recurrence_months_spin.value(),
        purchase_date_text=dialog.purchase_date_edit.text(),
        due_date_text=dialog.due_date_edit.text(),
        split=dialog.split_check.isChecked(),
        split_person_ids=tuple(_checked_ids(dialog.split_list)),
    )


def _select_if_listed(combo: QComboBox, value: object) -> None:
    """Select the entry keyed ``value``; keep the default when it is not listed.

    A person or category deactivated since the last save is gone from the combo.
    Unlike edit mode, a stale id is skipped instead of being added back.
    """
    index = combo.findData(value)
    if value is None or index < 0:
        return
    combo.setCurrentIndex(index)


def _apply_rateio(dialog: "ExpenseDialog", form: RememberedForm) -> None:
    """Restore the checkbox and the checked participants (owner included)."""
    dialog.split_check.setChecked(form.split)
    if not form.split:
        return
    for row in range(dialog.split_list.count()):
        item = dialog.split_list.item(row)
        checked = item.data(_ID_ROLE) in form.split_person_ids
        item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)


def _apply_plan(dialog: "ExpenseDialog", form: RememberedForm) -> None:
    """Restore installments, current installment, value type and recurrence.

    The current-installment maximum is widened first: before the dialog connects
    its signals nothing else keeps it in step with the installments spin.
    """
    dialog.installments_spin.setValue(form.installments)
    dialog.current_installment_spin.setMaximum(max(1, form.installments))
    dialog.current_installment_spin.setValue(form.current_installment)
    _select_if_listed(dialog.value_type_combo, form.value_type)
    _select_if_listed(dialog.recurring_combo, form.recurring)
    dialog.recurrence_months_spin.setValue(form.recurrence_months)


def apply_form(dialog: "ExpenseDialog", form: RememberedForm) -> None:
    """Write ``form`` into the dialog's widgets, skipping ids no longer listed.

    The person goes first because the rateio participant list is rebuilt from
    it; the participants' check marks are applied after that rebuild.
    """
    _select_if_listed(dialog.person_combo, form.person_id)
    refresh_participants(dialog, dialog._references)
    _select_if_listed(dialog.category_combo, form.category_id)
    _select_if_listed(dialog.payment_method_combo, form.payment_method_id)
    _select_if_listed(dialog.modality_combo, form.modality)
    _select_if_listed(dialog.debtor_combo, form.debtor_id)
    _apply_plan(dialog, form)
    dialog.purchase_date_edit.setText(form.purchase_date_text)
    dialog.due_date_edit.setText(form.due_date_text)
    _apply_rateio(dialog, form)
