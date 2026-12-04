"""Message boxes the expense edit asks before saving (pt-BR).

Each function blocks on a modal ``QMessageBox`` parented to the dialog and maps
the clicked button to a plain value. Closing a box counts as cancelling.
``ExpenseDialog`` takes replacements for tests, so no modal opens headless.
"""

from core.services.expense_edit import EditScope

from PySide6.QtWidgets import QMessageBox, QWidget


def confirm_apply_to_all(parent: QWidget, total_installments: int) -> bool:
    """Warn that expense-level changes reach every installment; True to proceed.

    Example:
        >>> confirm_apply_to_all(dialog, 12)  # True only on "Confirmar"
    """
    box = QMessageBox(parent)
    box.setWindowTitle("Alterar todas as parcelas")
    box.setText(
        f"Esta alteração vale para todas as {total_installments} parcelas"
        " deste gasto, inclusive as já pagas. Deseja continuar?"
    )
    confirm = box.addButton("Confirmar", QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.setFont(parent.font())
    box.exec()
    return box.clickedButton() is confirm


def confirm_apply_to_group(parent: QWidget, parts: int) -> bool:
    """Warn that expense-level changes reach every part of a rateio; True to proceed.

    Example:
        >>> confirm_apply_to_group(dialog, 3)  # True only on "Confirmar"
    """
    box = QMessageBox(parent)
    box.setWindowTitle("Alterar o rateio")
    box.setText(
        f"Esta alteração vale para as {parts} partes deste rateio (de todas as"
        " pessoas), inclusive as parcelas já pagas. Deseja continuar?"
    )
    confirm = box.addButton("Confirmar", QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.setFont(parent.font())
    box.exec()
    return box.clickedButton() is confirm


def ask_edit_scope(parent: QWidget) -> EditScope | None:
    """Ask whether amount/due-date changes hit one installment or the following.

    Returns None when the user cancels or closes the box.

    Example:
        >>> ask_edit_scope(dialog)  # "only_this" | "this_and_following" | None
    """
    box = QMessageBox(parent)
    box.setWindowTitle("Alterar parcelas")
    box.setText("Aplicar a mudança de valor ou vencimento a quais parcelas?")
    only_this = box.addButton("Só esta parcela", QMessageBox.ButtonRole.AcceptRole)
    following = box.addButton("Esta e as seguintes", QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.setFont(parent.font())
    box.exec()
    clicked = box.clickedButton()
    if clicked is only_this:
        return "only_this"
    return "this_and_following" if clicked is following else None


def notify_skipped(parent: QWidget, numbers: list[int]) -> None:
    """Tell the user which installments kept their value because they were paid."""
    listed = ", ".join(str(number) for number in numbers)
    box = QMessageBox(parent)
    box.setWindowTitle("Parcelas não alteradas")
    box.setText(
        f"As parcelas {listed} já têm pagamento e não tiveram valor nem"
        " vencimento alterados."
    )
    box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    box.setFont(parent.font())
    box.exec()
