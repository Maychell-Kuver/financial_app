"""PaymentActionBar — the status buttons shown above the expenses table.

Each button mirrors one QAction owned by the window ("Marcar como paga",
"Desfazer pagamento"): same text, same enabled state, and a click triggers it.
The right-click menu uses the same actions, so both paths run the same code.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QWidget


def _action_button(action: QAction, parent: QWidget) -> QToolButton:
    """A text-only button bound to ``action`` (text, enabled state and trigger)."""
    button = QToolButton(parent)
    button.setDefaultAction(action)
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    return button


class PaymentActionBar(QWidget):
    """A row with the pay and undo buttons, aligned to the left.

    Example:
        >>> bar = PaymentActionBar(window.mark_paid_action, window.undo_paid_action)
        >>> bar.mark_paid_button.text()
        'Marcar como paga'
    """

    def __init__(
        self,
        mark_paid_action: QAction,
        undo_paid_action: QAction,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.mark_paid_button = _action_button(mark_paid_action, self)
        self.undo_paid_button = _action_button(undo_paid_action, self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.mark_paid_button)
        layout.addWidget(self.undo_paid_button)
        layout.addStretch(1)
