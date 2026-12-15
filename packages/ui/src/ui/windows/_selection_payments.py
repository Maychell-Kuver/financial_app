"""SelectionPayments — pay or reopen the installments behind the selected rows.

Kept apart from ``main_window.py`` so the window stays a thin shell. The window
hands over its table, the payment viewmodel and the two QActions; this helper
keeps, per table row, the installment ids the row stands for (a rateio summary
stands for all its parts), enables the actions only when the selection has an
installment, and runs the batch in the viewmodel.
"""

from collections.abc import Callable, Sequence

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QTableWidget

from ui.dto import BulkPaymentResult, InstallmentRow
from ui.expense_selection import row_installment_ids, unique_installment_ids
from ui.viewmodels.installment_payment import InstallmentPaymentViewModel

# A batch use case of the viewmodel: mark_paid_many or undo_paid_many.
_BatchChange = Callable[[Sequence[int]], BulkPaymentResult]


class SelectionPayments:
    """Wire the pay/undo actions to every selected row of the expenses table.

    Example:
        >>> payments = SelectionPayments(table, vm, mark_action, undo_action, on_done)
        >>> payments.set_rows(shown_rows)  # after each table fill
    """

    def __init__(
        self,
        table: QTableWidget,
        payments: InstallmentPaymentViewModel,
        actions: tuple[QAction, QAction],
        on_done: Callable[[BulkPaymentResult], None],
    ) -> None:
        """``actions`` is (mark paid, undo); ``on_done`` gets each batch result."""
        self._table = table
        self._payments = payments
        self._actions = actions
        self._on_done = on_done
        self._row_ids: list[tuple[int, ...]] = []
        actions[0].triggered.connect(self.mark_selected)
        actions[1].triggered.connect(self.undo_selected)
        table.selectionModel().selectionChanged.connect(self.refresh_enabled)
        self.refresh_enabled()

    def set_rows(self, rows: list[InstallmentRow]) -> None:
        """Remember what each shown row stands for, in table order."""
        self._row_ids = [row_installment_ids(row) for row in rows]
        self.refresh_enabled()

    def selected_ids(self) -> list[int]:
        """The installment ids of the selected rows, without repeats."""
        rows = sorted(i.row() for i in self._table.selectionModel().selectedRows())
        groups = [self._row_ids[r] for r in rows if 0 <= r < len(self._row_ids)]
        return unique_installment_ids(groups)

    def refresh_enabled(self) -> None:
        """Enable the actions (and the buttons bound to them) only with a target."""
        has_target = bool(self.selected_ids())
        for action in self._actions:
            action.setEnabled(has_target)

    def mark_selected(self) -> None:
        """Pay every selected installment today."""
        self._apply(self._payments.mark_paid_many)

    def undo_selected(self) -> None:
        """Reopen every selected installment."""
        self._apply(self._payments.undo_paid_many)

    def _apply(self, change: _BatchChange) -> None:
        """Run the batch on the selection; an empty selection does nothing."""
        ids = self.selected_ids()
        if ids:
            self._on_done(change(ids))
