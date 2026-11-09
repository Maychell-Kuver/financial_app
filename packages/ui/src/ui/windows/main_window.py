"""MainWindow — the master-detail shell listing a period's installments.

The window stacks a ``MonthSelector`` on top, a ``QTableWidget`` of the period's
installments in the middle, and a bottom bar carrying the "Lançar gasto" button. It
takes an injected ``session_factory`` (defaulting to the real one from
``db.session``) so tests can bind it to a migrated engine. The window is a thin
view: it reads rows from ``InstallmentListViewModel`` and reloads whenever the
selector announces a new period — no business logic lives here.

Serves Requirement 9.1 (selector + table + action bar), 9.2 (reload on period
change), 9.5 (defaults to the current period) and 10.1 (pt-BR button label).
"""

from typing import Protocol

from sqlalchemy.orm import Session, sessionmaker

from db.session import create_db_engine, create_session_factory

from ui.dto import InstallmentRow
from ui.viewmodels.expense_list import InstallmentListViewModel, RefLookup
from ui.viewmodels.references import ReferenceDataViewModel
from ui.widgets.month_selector import MonthSelector
from ui.windows.expense_dialog import ExpenseDialog

from PySide6.QtWidgets import (
    QDialog,
    QMainWindow,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class _Dialog(Protocol):
    """The slice of a dialog the window needs: a modal ``exec`` returning a code.

    ``QDialog.exec`` returns an int matching ``QDialog.DialogCode``; the window
    only reads that return value to decide whether to reload, so an injected
    test stub can satisfy this without being a real QDialog.
    """

    def exec(self) -> int: ...


class _DialogFactory(Protocol):
    """A zero-argument factory building the expense dialog on demand.

    The real factory returns an ``ExpenseDialog`` parented to the window; tests
    inject a factory returning a stub so no real modal opens under offscreen.
    """

    def __call__(self) -> _Dialog: ...

_COLUMN_HEADERS = (
    "Nome",
    "Parcela",
    "Valor",
    "Vencimento",
    "Forma de pagamento",
    "Categoria",
    "Status",
)


def _default_session_factory() -> sessionmaker[Session]:
    """Build the production session factory from the app database."""
    return create_session_factory(create_db_engine())


def _build_ref_lookup(session: Session) -> RefLookup:
    """Build the id→label lookups the row mapping needs, once per reload.

    Reads the payment-method and category reference lists through the
    ReferenceDataViewModel and folds them into the id→name dicts
    ``InstallmentListViewModel`` resolves row labels from.
    """
    references = ReferenceDataViewModel(session)
    payment_methods = {ref.id: ref.name for ref in references.payment_methods()}
    categories = {ref.id: ref.name for ref in references.categories()}
    return RefLookup(payment_methods=payment_methods, categories=categories)


def _row_values(row: InstallmentRow) -> tuple[str, ...]:
    """Render one InstallmentRow as the ordered column strings for the table."""
    return (
        row.name,
        row.installment_label,
        row.amount_display,
        row.due_date_display,
        row.payment_method_label,
        row.category_label,
        row.status,
    )


class MainWindow(QMainWindow):
    """The application's main window: period selector, table and action bar.

    Reads the current period's installments through ``InstallmentListViewModel`` and
    repopulates the table on every ``period_changed``. The ``session_factory``
    is injected so tests drive a migrated database; it defaults to the real one.
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
        dialog_factory: _DialogFactory | None = None,
    ) -> None:
        """Assemble the layout, wire the selector, and load the current period.

        ``dialog_factory`` is injected so tests drive the launch flow without
        opening a real modal; it defaults to building a real ``ExpenseDialog``
        parented to this window.
        """
        super().__init__()
        self._session_factory = session_factory or _default_session_factory()
        self._dialog_factory = dialog_factory or self._default_dialog_factory
        self.selector = MonthSelector(self)
        self.table = self._build_table()
        self.launch_button = QPushButton("Lançar gasto", self)
        self._build_layout()
        self.selector.period_changed.connect(self._reload)
        self.launch_button.clicked.connect(self._open_expense_dialog)
        self._reload(self.selector.selected_year(), self.selector.selected_month())

    def _default_dialog_factory(self) -> _Dialog:
        """Build the real expense dialog parented to this window."""
        return ExpenseDialog(self._session_factory, parent=self)

    def _open_expense_dialog(self) -> None:
        """Launch the expense dialog; reload the table when it saves.

        Runs the (injected) dialog modally. ``ExpenseDialog`` accepts only after
        a successful save, so an Accepted result means a new expense landed and
        the current period must be re-read (Requirement 9.3, 9.4).
        """
        dialog = self._dialog_factory()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._reload(
                self.selector.selected_year(), self.selector.selected_month()
            )

    def _build_table(self) -> QTableWidget:
        """Create the installments table with its pt-BR column headers."""
        table = QTableWidget(0, len(_COLUMN_HEADERS), self)
        table.setHorizontalHeaderLabels(list(_COLUMN_HEADERS))
        return table

    def _build_layout(self) -> None:
        """Stack the selector, table and action bar vertically."""
        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.addWidget(self.selector)
        layout.addWidget(self.table)
        layout.addWidget(self.launch_button)
        self.setCentralWidget(central)

    def _reload(self, year: int, month: int) -> None:
        """Reload the table with the installments for the given period."""
        rows = self._rows_for_period(year, month)
        self._fill_table(rows)

    def _rows_for_period(self, year: int, month: int) -> list[InstallmentRow]:
        """Read the period's installment rows in a short-lived read session."""
        session = self._session_factory()
        try:
            refs = _build_ref_lookup(session)
            return InstallmentListViewModel(session, refs).rows_for_period(year, month)
        finally:
            session.close()

    def _fill_table(self, rows: list[InstallmentRow]) -> None:
        """Replace the table contents with the given rows."""
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column_index, value in enumerate(_row_values(row)):
                self.table.setItem(
                    row_index, column_index, QTableWidgetItem(value)
                )
