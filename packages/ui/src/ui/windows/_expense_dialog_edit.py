"""Edit-mode helpers for ExpenseDialog: prefill, locking and the draft.

Kept apart from ``expense_dialog.py`` so the dialog stays a thin controller.
The functions take the dialog as first argument (like ``_expense_dialog_build``)
and only move values between the stored expense and the form widgets.
"""

from dataclasses import replace
from typing import TYPE_CHECKING

from ui.dto import CardRef, ExpenseDraft
from ui.formatting import centavos_to_reais_str, date_to_br
from ui.viewmodels.expense_edit import EditTarget
from ui.windows._expense_dialog_build import (
    _requires_debtor,
    draft_from_dialog,
)
from ui.windows._expense_dialog_items import prefill_items

from PySide6.QtWidgets import QComboBox

if TYPE_CHECKING:
    from ui.windows._expense_dialog_build import DialogReferences
    from ui.windows.expense_dialog import ExpenseDialog

_INACTIVE_LABEL = "(inativo) #{}"


def _select_or_add(combo: QComboBox, value: int) -> None:
    """Select the entry keyed ``value``, adding it when it is not listed.

    A person or category deactivated after the expense was saved is missing from
    the combos; adding it keeps the edit from silently switching it to another.
    """
    index = combo.findData(value)
    if index < 0:
        combo.addItem(_INACTIVE_LABEL.format(value), value)
        index = combo.findData(value)
    combo.setCurrentIndex(index)


def prefill_for_edit(dialog: "ExpenseDialog", target: EditTarget) -> None:
    """Fill every form field from the clicked installment and its expense."""
    expense, installment = target.expense, target.installment
    dialog.name_edit.setText(expense.name)
    amount = centavos_to_reais_str(installment.amount)
    dialog.amount_edit.setText(amount.removeprefix("R$").strip())
    _select_or_add(dialog.person_combo, expense.person_id)
    _select_or_add(dialog.category_combo, expense.category_id)
    _select_or_add(dialog.payment_method_combo, expense.payment_method_id)
    if expense.debtor_id is not None:
        _select_or_add(dialog.debtor_combo, expense.debtor_id)
    if expense.creditor_id is not None:
        _select_or_add(dialog.creditor_combo, expense.creditor_id)
    if expense.modality is not None:
        dialog.modality_combo.setCurrentIndex(dialog.modality_combo.findData(expense.modality))
    _fill_dates(dialog, target)
    _fill_plan_shape(dialog, target)
    _fill_status(dialog, target)
    prefill_items(dialog, target)


def _fill_status(dialog: "ExpenseDialog", target: EditTarget) -> None:
    """Show the Status row with the clicked installment's current status."""
    dialog.form_layout.setRowVisible(dialog.status_combo, True)
    dialog.status_combo.setCurrentIndex(dialog.status_combo.findData(target.paid))


def chosen_status(dialog: "ExpenseDialog", target: EditTarget) -> bool | None:
    """The status to save: True (Pago) / False (Pendente), or None when unchanged.

    Unchanged means "leave the payments alone", so an edit that switches to an
    auto-paid method still gets its automatic payment.

    Example:
        >>> chosen_status(dialog, target)  # combo still shows the loaded status
        None
    """
    paid = bool(dialog.status_combo.currentData())
    return None if paid == target.paid else paid


def _fill_dates(dialog: "ExpenseDialog", target: EditTarget) -> None:
    """Purchase date from the expense, due date from the clicked installment."""
    purchase = target.expense.purchase_date
    dialog.purchase_date_edit.setText(date_to_br(purchase) if purchase else "")
    dialog.due_date_edit.setText(date_to_br(target.installment.due_date))


def _fill_plan_shape(dialog: "ExpenseDialog", target: EditTarget) -> None:
    """Show the plan size; the amount is then the value of one installment."""
    total = target.expense.total_installments
    dialog.installments_spin.setValue(total)
    dialog.current_installment_spin.setMaximum(max(1, total))
    dialog.setWindowTitle("Editar gasto")


def lock_plan_fields(dialog: "ExpenseDialog") -> None:
    """Disable the fields that would regenerate the installment plan."""
    for widget in (
        dialog.installments_spin,
        dialog.current_installment_spin,
        dialog.recurring_combo,
        dialog.recurrence_months_spin,
        dialog.value_type_combo,
    ):
        widget.setEnabled(False)


def build_edit_draft(
    dialog: "ExpenseDialog",
    refs: "DialogReferences",
    target: EditTarget,
    card: CardRef | None,
) -> ExpenseDraft:
    """Draft from the form, keeping a hidden debtor the expense already had.

    A split part keeps its debtor on categories that do not require one; the
    debtor combo is hidden then, so the form alone would erase it.
    """
    draft = draft_from_dialog(dialog, refs, card)
    keeps_debtor = (
        draft.debtor_id is None
        and draft.category_id == target.expense.category_id
        and not _requires_debtor(dialog, refs)
    )
    if keeps_debtor:
        return replace(draft, debtor_id=target.expense.debtor_id)
    return draft
