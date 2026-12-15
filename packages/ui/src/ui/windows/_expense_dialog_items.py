"""Items-mode helpers for ExpenseDialog: the Simples/Detalhado selector.

Kept apart from ``expense_dialog.py`` so the dialog stays a thin controller. The
functions take the dialog as first argument (like ``_expense_dialog_build``) and
only move state between the dialog's items list and its widgets. In detailed
mode the amount field is read-only and shows the sum of the items; the draft
builder reads the same items, so the field and the saved total always agree.
"""

from typing import TYPE_CHECKING

from core.domain import ExpenseItem
from core.services.expense_items import sum_items

from ui.formatting import centavos_to_reais_str
from ui.viewmodels.expense_edit import EditTarget

from PySide6.QtWidgets import QComboBox, QPushButton

if TYPE_CHECKING:
    from ui.windows.expense_dialog import ExpenseDialog

# 'Modo' selector entries (first is the default); the data is what the code reads.
_MODES: tuple[tuple[str, str], ...] = (("Simples", "simple"), ("Detalhado", "detailed"))


def attach_items_widgets(dialog: "ExpenseDialog") -> None:
    """Create the mode selector and the "Adicionar itens" button."""
    dialog.mode_combo = QComboBox(dialog)
    for label, code in _MODES:
        dialog.mode_combo.addItem(label, code)
    dialog.items_button = QPushButton("Adicionar itens", dialog)


def is_detailed(dialog: "ExpenseDialog") -> bool:
    """Tell whether the mode selector is on 'Detalhado'."""
    return dialog.mode_combo.currentData() == "detailed"


def _shown_total(dialog: "ExpenseDialog") -> str:
    """The sum of the items as the amount field shows it ("60,00").

    While editing a plan the field is the value of one installment, so the sum
    is divided by the installments (a unique payment divides by 1).
    """
    divisor = dialog.installments_spin.value() if dialog._edit_target else 1
    shown = centavos_to_reais_str(sum_items(dialog.items) // max(divisor, 1))
    return shown.removeprefix("R$").strip()


def apply_mode(dialog: "ExpenseDialog") -> None:
    """Show the items button and lock the amount in detailed mode.

    The value-type selector only makes sense for a typed amount, so detailed
    mode hides it: the total is always the sum of the items.
    """
    detailed = is_detailed(dialog)
    dialog.form_layout.setRowVisible(dialog.items_button, detailed)
    dialog.amount_edit.setReadOnly(detailed)
    if not detailed:
        return
    dialog.value_type_label.setVisible(False)
    dialog.value_type_combo.setVisible(False)
    dialog.amount_edit.setText(_shown_total(dialog))


def set_items(dialog: "ExpenseDialog", items: list[ExpenseItem]) -> None:
    """Replace the dialog's items and refresh the amount they sum to."""
    dialog._items = list(items)
    apply_mode(dialog)


def prefill_items(dialog: "ExpenseDialog", target: EditTarget) -> None:
    """Edit mode: open in the mode the expense was saved in, with its items.

    The selector is disabled while editing: turning a detailed purchase into a
    simple one, or the opposite, is a different edit than this dialog offers.
    """
    dialog._items = list(target.items)
    code = "detailed" if target.items else "simple"
    dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData(code))
    dialog.mode_combo.setEnabled(False)
