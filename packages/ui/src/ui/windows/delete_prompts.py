"""Message boxes the expense deletion asks (pt-BR).

``DeletePrompts`` blocks on a modal ``QMessageBox`` parented to the window and
maps the clicked button to a plain value. Cancel is the default and the escape
button, and closing a box counts as cancelling. ``DeleteFlow`` takes any object
with the same four methods, so tests never open a modal.
"""

from core.services.expense_delete import DeleteScope

from PySide6.QtWidgets import QMessageBox, QWidget

_SCOPE_BUTTONS: dict[str, tuple[tuple[str, DeleteScope], ...]] = {
    "plan": (
        ("Só esta parcela", "only_this"),
        ("Esta e as seguintes", "this_and_following"),
        ("Todas as parcelas", "all"),
    ),
    "recurring": (
        ("Só este mês", "only_this"),
        ("Este e os seguintes", "this_and_following"),
    ),
}
_SCOPE_QUESTION: dict[str, str] = {
    "plan": "Este gasto é parcelado. Quais parcelas você quer apagar?",
    "recurring": "Este gasto é recorrente. Quais meses você quer apagar?",
}


def _rateio_note(parts: int) -> str:
    """Extra sentence telling a rateio goes as a whole; empty for a lone expense."""
    if parts <= 1:
        return ""
    return f"\n\nIsso vale para as {parts} partes do rateio (de todas as pessoas)."


class DeletePrompts:
    """The real delete questions, parented to the window that asks them."""

    def __init__(self, parent: QWidget) -> None:
        self._parent = parent

    def ask_scope(self, kind: str, parts: int) -> DeleteScope | None:
        """Ask which installments or months to delete; None when cancelled.

        Example:
            >>> DeletePrompts(window).ask_scope("plan", 1)  # "all", "only_this", ...
        """
        box = self._box("Apagar gasto", _SCOPE_QUESTION[kind] + _rateio_note(parts))
        buttons = [
            (box.addButton(label, QMessageBox.ButtonRole.AcceptRole), scope)
            for label, scope in _SCOPE_BUTTONS[kind]
        ]
        self._arm_cancel(box)
        box.exec()
        clicked = box.clickedButton()
        return next((scope for button, scope in buttons if button is clicked), None)

    def confirm(self, parts: int) -> bool:
        """Confirm deleting a single expense; True only on "Confirmar"."""
        text = "Apagar este gasto? Esta ação não pode ser desfeita."
        return self._confirm("Apagar gasto", text + _rateio_note(parts))

    def confirm_paid(self, paid_installments: int) -> bool:
        """Warn that payments registered by hand will be deleted too."""
        text = (
            f"{paid_installments} parcela(s) a apagar já têm pagamento registrado."
            " Os pagamentos serão apagados junto. Deseja continuar?"
        )
        return self._confirm("Parcelas com pagamento", text)

    def show_errors(self, errors: list[str]) -> None:
        """Tell the user why nothing was deleted."""
        box = self._box("Não foi possível apagar", "\n".join(errors))
        box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
        box.exec()

    def _confirm(self, title: str, text: str) -> bool:
        box = self._box(title, text)
        confirm = box.addButton("Confirmar", QMessageBox.ButtonRole.AcceptRole)
        self._arm_cancel(box)
        box.exec()
        return box.clickedButton() is confirm

    def _box(self, title: str, text: str) -> QMessageBox:
        box = QMessageBox(self._parent)
        box.setWindowTitle(title)
        box.setText(text)
        box.setFont(self._parent.font())
        return box

    @staticmethod
    def _arm_cancel(box: QMessageBox) -> None:
        """Add Cancelar as the default and escape button, so Enter never deletes."""
        cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
